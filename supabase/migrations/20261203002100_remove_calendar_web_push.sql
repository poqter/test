begin;

-- This migration must follow deployment of the Kakao-only worker.
-- Do not silently delete real subscriptions or delivery history.
lock table private.feedback_push_tickets, private.feedback_push_devices,
    private.calendar_feedback_deliveries in access exclusive mode;
do $$
begin
 if exists(select from private.feedback_push_devices)
 or exists(select from private.feedback_push_tickets where expires_at>clock_timestamp())
 or exists(select from private.calendar_feedback_deliveries where channel='push') then
    raise exception 'Web Push registration or history exists; stop before cleanup';
 end if;
end;
$$;

alter table private.calendar_feedback_deliveries
 drop constraint calendar_feedback_deliveries_channel_check,
 add constraint calendar_feedback_deliveries_channel_check check(channel='kakao');

create or replace function public.calendar_feedback_claim(p_batch uuid,p_channel text)
returns jsonb language plpgsql security definer set search_path='' as $$
declare
    event_key uuid;
    candidate record;
    attempt uuid;
begin
    if p_channel is distinct from 'kakao' then return null; end if;
    select event_id into event_key from private.feedback_dispatch_candidates where batch_id=p_batch limit 1;
    if event_key is null then return null; end if;
    perform pg_advisory_xact_lock(hashtextextended(event_key::text,0));
    select n.recipient,n.title,n.is_reply,count(*) as unread_count into candidate
    from private.feedback_dispatch_candidates n
    where n.batch_id=p_batch and n.due_at<=clock_timestamp() and n.due_at>now()-interval '1 day' and n.read_at is null
    group by n.recipient,n.title,n.is_reply;
    if not found then return null; end if;
    if exists(select 1 from private.calendar_feedback_preferences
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

create or replace function public.feedback_dispatch_due()
returns table(batch uuid,channel text)
language sql stable security definer set search_path='' as $$
 select n.batch_id,'kakao'::text
 from private.feedback_dispatch_candidates n
 where n.due_at<=now() and n.due_at>now()-interval '1 day' and n.read_at is null
 and not exists(select from private.calendar_feedback_deliveries d where d.batch_id=n.batch_id and d.channel='kakao')
 and exists(select from public.kakao_multi_connections k where k.owner_id=n.recipient and k.status='connected' and k.talk_message_granted)
 and not exists(select from private.calendar_feedback_preferences where owner_id=n.recipient and not enabled)
 and not exists(select from public.kakao_multi_preferences where owner_id=n.recipient and admin_paused)
 group by n.batch_id order by min(n.due_at),n.batch_id limit 24;
$$;

create or replace function public.feedback_dispatch_context(p_attempt uuid) returns jsonb language plpgsql security definer set search_path='' as $$
declare d record;
begin
 select n.recipient into d from private.calendar_feedback_deliveries x join private.feedback_dispatch_candidates n using(batch_id)
 where x.attempt_id=p_attempt and x.channel='kakao' and x.state='claimed' and n.read_at is null and n.due_at<=now() and n.due_at>now()-interval '1 day' limit 1;
 if not found then return null; end if;
 if exists(select from private.calendar_feedback_preferences where owner_id=d.recipient and not enabled)
 or exists(select from public.kakao_multi_preferences where owner_id=d.recipient and admin_paused) then return null; end if;
 return(select jsonb_build_object('encrypted_tokens',encrypted_tokens,'generation',generation)
 from public.kakao_multi_connections where owner_id=d.recipient and status='connected' and talk_message_granted);
end; $$;


drop function public.feedback_dispatch_finish(uuid,text,text[]);
create function public.feedback_dispatch_finish(p_attempt uuid,p_state text)
returns void language plpgsql security definer set search_path='' as $$
begin
 if p_state not in ('accepted','uncertain','failed','skipped') then raise exception 'Invalid status'; end if;
 update private.calendar_feedback_deliveries set state=p_state
 where attempt_id=p_attempt and channel='kakao' and state='claimed';
end;
$$;
revoke all on function public.feedback_dispatch_finish(uuid,text) from public,anon,authenticated;
grant execute on function public.feedback_dispatch_finish(uuid,text) to service_role;

drop function public.feedback_push_enroll();
drop function public.feedback_push_register(uuid,text);
drop function public.feedback_push_identity(jsonb,text);
drop table private.feedback_push_tickets,private.feedback_push_devices,private.feedback_push_identity;

notify pgrst, 'reload schema';
commit;
