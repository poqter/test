begin;
create table private.calendar_feedback_deliveries (
    batch_id uuid not null,
    channel text not null check (channel in ('kakao','push')),
    attempt_id uuid not null unique default gen_random_uuid(),
    state text not null default 'claimed' check (state in ('claimed','accepted','uncertain','skipped','failed')),
    claimed_at timestamptz not null default clock_timestamp(),
    primary key(batch_id,channel)
);
create index calendar_feedback_due on private.calendar_feedback_receipts(due_at,batch_id)
    where read_at is null;

-- Claim separately for each channel, immediately before calling the provider.
-- A lost response retains its claim because delivery may already have occurred.
create function public.calendar_feedback_claim(p_batch uuid,p_channel text)
returns jsonb language plpgsql security definer set search_path='' as $$
declare
    event_key uuid;
    candidate record;
    attempt uuid;
begin
    if p_channel not in ('kakao','push') then raise exception 'Unknown channel'; end if;
    select event_id into event_key from private.calendar_feedback_receipts where batch_id=p_batch limit 1;
    if event_key is null then return null; end if;
    perform pg_advisory_xact_lock(hashtextextended(event_key::text,0));
    select n.recipient,e.title,count(*) as unread_count into candidate
    from private.calendar_feedback_receipts n
    join public.sales_reviews r on r.id=n.review_id and r.deleted_at is null
    join public.sales_events e on e.id=n.event_id and e.deleted_at is null and e.owner=n.recipient
    join public.profiles employee on employee.id=n.recipient and employee.is_active
    where n.batch_id=p_batch and n.due_at<=clock_timestamp() and n.read_at is null
    group by n.recipient,e.title;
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
                              'event_id',event_key,'title',candidate.title,'count',candidate.unread_count);
end;
$$;
revoke all on function public.calendar_feedback_claim(uuid,text) from public,anon,authenticated;
grant execute on function public.calendar_feedback_claim(uuid,text) to service_role;
commit;
