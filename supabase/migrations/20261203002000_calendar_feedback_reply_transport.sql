begin;

-- Keep historical replies visible in the web inbox without sending them.
alter table private.calendar_feedback_replies
    add column delivery_batch_id uuid,
    add column due_at timestamptz;
create index calendar_feedback_replies_delivery_due on private.calendar_feedback_replies(due_at,delivery_batch_id)
    where read_at is null and due_at is not null;
create index calendar_feedback_replies_delivery_batch on private.calendar_feedback_replies(delivery_batch_id)
    where delivery_batch_id is not null;
create index calendar_feedback_replies_delivery_group on private.calendar_feedback_replies(recipient,author,due_at)
    where read_at is null and due_at is not null;

-- Verify both directions against the original event and review before dispatch.
create view private.feedback_dispatch_candidates as
    select n.batch_id,n.event_id,n.recipient,n.due_at,n.read_at,e.title,false as is_reply
    from private.calendar_feedback_receipts n
    join public.sales_reviews r on r.id=n.review_id and r.deleted_at is null
    join public.sales_events e on e.id=n.event_id and e.owner=n.recipient and e.deleted_at is null
    join public.profiles p on p.id=n.recipient and p.is_active
    union all
    select n.delivery_batch_id,e.id,n.recipient,n.due_at,n.read_at,e.title,true
    from private.calendar_feedback_replies n
    join public.sales_reviews r on r.id=n.review_id and r.reviewer=n.recipient and r.deleted_at is null
    join public.sales_events e on e.id=r.event and e.owner=n.author and e.deleted_at is null
    join public.profiles p on p.id=n.recipient and p.is_active
    where n.delivery_batch_id is not null and n.due_at is not null;
revoke all on private.feedback_dispatch_candidates from public,anon,authenticated;

-- Batch unread replies for the same event, sender and original reviewer for one minute.
create function private.calendar_feedback_reply_queue() returns trigger
language plpgsql security definer set search_path='' as $$
declare
    event_key uuid;
    queued_at timestamptz;
    batch uuid;
    deadline timestamptz;
begin
    select r.event into strict event_key from public.sales_reviews r where r.id=new.review_id;
    perform pg_advisory_xact_lock(hashtextextended(event_key::text,0));
    queued_at:=clock_timestamp();
    select a.delivery_batch_id,a.due_at into batch,deadline
    from private.calendar_feedback_replies a
    join public.sales_reviews r on r.id=a.review_id and r.event=event_key and r.deleted_at is null
    where a.recipient=new.recipient and a.author=new.author and a.read_at is null
        and a.due_at>queued_at and a.delivery_batch_id is not null
    order by a.due_at desc limit 1;
    new.delivery_batch_id:=coalesce(batch,gen_random_uuid());
    new.due_at:=coalesce(deadline,queued_at+interval '60 seconds');
    return new;
end;
$$;
revoke all on function private.calendar_feedback_reply_queue() from public,anon,authenticated;
create trigger calendar_feedback_reply_queue before insert on private.calendar_feedback_replies
    for each row execute function private.calendar_feedback_reply_queue();
create trigger feedback_reply_dispatch_arm after insert on private.calendar_feedback_replies
    for each row execute function private.feedback_dispatch_arm();

-- Coordinate reading with delivery claims as the employee receipt path does.
create or replace function public.calendar_feedback_reply_read(p_ids uuid[]) returns void
language plpgsql security definer set search_path='' as $$
declare event_key uuid;
begin
    for event_key in
        select distinct r.event from private.calendar_feedback_replies a
        join public.sales_reviews r on r.id=a.review_id
        where a.recipient=auth.uid() and a.id=any(p_ids) and a.read_at is null
        order by r.event
    loop
        perform pg_advisory_xact_lock(hashtextextended(event_key::text,0));
    end loop;
    update private.calendar_feedback_replies set read_at=clock_timestamp()
    where recipient=auth.uid() and id=any(p_ids) and read_at is null;
end;
$$;

create or replace function public.calendar_feedback_claim(p_batch uuid,p_channel text)
returns jsonb language plpgsql security definer set search_path='' as $$
declare
    event_key uuid;
    candidate record;
    attempt uuid;
begin
    if p_channel not in ('kakao','push') then raise exception 'Unknown channel'; end if;
    select event_id into event_key from private.feedback_dispatch_candidates where batch_id=p_batch limit 1;
    if event_key is null then return null; end if;
    perform pg_advisory_xact_lock(hashtextextended(event_key::text,0));
    select n.recipient,n.title,n.is_reply,count(*) as unread_count into candidate
    from private.feedback_dispatch_candidates n
    where n.batch_id=p_batch and n.due_at<=clock_timestamp() and n.due_at>now()-interval '1 day' and n.read_at is null
    group by n.recipient,n.title,n.is_reply;
    if not found then return null; end if;
    if p_channel='kakao' and exists(select 1 from private.calendar_feedback_preferences
                                    where owner_id=candidate.recipient and not enabled) then
        insert into private.calendar_feedback_deliveries(batch_id,channel,state)
        values(p_batch,p_channel,'skipped') on conflict do nothing;
        return null;
    end if;
    insert into private.calendar_feedback_deliveries(batch_id,channel) values(p_batch,p_channel)
        on conflict do nothing returning attempt_id into attempt;
    if attempt is null then return null; end if;
    return jsonb_build_object('attempt_id',attempt,'recipient',candidate.recipient,
                              'event_id',event_key,'title',candidate.title,'count',candidate.unread_count,'is_reply',candidate.is_reply);
end;
$$;

create or replace function public.feedback_dispatch_due() returns table(batch uuid,channel text) language sql stable security definer set search_path='' as $$
 select n.batch_id,c.kind from private.feedback_dispatch_candidates n
 cross join (values ('kakao'),('push')) c(kind)
 where n.due_at<=now() and n.due_at>now()-interval '1 day' and n.read_at is null
 and not exists(select from private.calendar_feedback_deliveries d where d.batch_id=n.batch_id and d.channel=c.kind)
 and case c.kind when 'push' then exists(select from private.feedback_push_devices where owner_id=n.recipient)
 else exists(select from public.kakao_multi_connections k where k.owner_id=n.recipient and k.status='connected' and k.talk_message_granted)
 and not exists(select from private.calendar_feedback_preferences where owner_id=n.recipient and not enabled)
 and not exists(select from public.kakao_multi_preferences where owner_id=n.recipient and admin_paused)
 end group by n.batch_id,c.kind order by min(n.due_at),n.batch_id,c.kind limit 24;
$$;

create or replace function public.feedback_dispatch_context(p_attempt uuid) returns jsonb language plpgsql security definer set search_path='' as $$
declare d record;
begin
 select n.recipient,x.channel into d from private.calendar_feedback_deliveries x join private.feedback_dispatch_candidates n using(batch_id)
 where x.attempt_id=p_attempt and x.state='claimed' and n.read_at is null and n.due_at<=now() and n.due_at>now()-interval '1 day' limit 1;
 if not found then return null; end if;
 if d.channel='push' then return(select jsonb_agg(endpoint) from private.feedback_push_devices where owner_id=d.recipient); end if;
 if exists(select from private.calendar_feedback_preferences where owner_id=d.recipient and not enabled)
 or exists(select from public.kakao_multi_preferences where owner_id=d.recipient and admin_paused) then return null; end if;
 return(select jsonb_build_object('encrypted_tokens',encrypted_tokens,'generation',generation)
 from public.kakao_multi_connections where owner_id=d.recipient and status='connected' and talk_message_granted);
end; $$;

create or replace function public.feedback_dispatch_finish(p_attempt uuid,p_state text,p_expired text[] default '{}') returns void language plpgsql security definer set search_path='' as $$
begin
 if p_state not in ('accepted','uncertain','failed','skipped') then raise exception 'Invalid status'; end if;
 delete from private.feedback_push_devices dev where dev.endpoint=any(p_expired) and exists(select from private.calendar_feedback_deliveries d
 join private.feedback_dispatch_candidates n using(batch_id) where d.attempt_id=p_attempt and d.channel='push' and n.recipient=dev.owner_id);
 update private.calendar_feedback_deliveries set state=p_state where attempt_id=p_attempt and state='claimed';
end; $$;

create or replace function private.feedback_dispatch_tick() returns void language plpgsql security definer set search_path='' as $$
begin
 perform pg_advisory_xact_lock(hashtextextended('feedback-dispatch-timer',0));
 if private.calendar_feedback_delivery_due() then
   if not exists(select from net.http_request_queue where url='https://zaynrfzzrtuiherbhoee.supabase.co/functions/v1/calendar-feedback-dispatch') then
     perform private.calendar_feedback_wake_if_due();
   end if;
 elsif not exists(select from private.calendar_feedback_receipts where read_at is null and due_at>now())
   and not exists(select from private.calendar_feedback_replies where read_at is null and due_at>now()) then
   perform cron.unschedule(jobid) from cron.job where jobname='calendar-feedback-delivery';
 end if;
end; $$;

commit;

