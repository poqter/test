begin;

-- Only new event reviews enter the inbox. Historical reviews remain in sales_reviews.
create table private.calendar_feedback_receipts (
    review_id uuid primary key references public.sales_reviews(id) on delete cascade,
    event_id uuid not null references public.sales_events(id) on delete cascade,
    recipient uuid not null references public.profiles(id),
    sender uuid not null references public.profiles(id),
    batch_id uuid not null,
    due_at timestamptz not null,
    read_at timestamptz
);
create index calendar_feedback_pending on private.calendar_feedback_receipts
    (event_id, recipient, sender, due_at desc) where read_at is null;
create index calendar_feedback_inbox on private.calendar_feedback_receipts
    (recipient, due_at desc);

create function private.calendar_feedback_enqueue() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
    employee uuid;
    batch uuid;
    deadline timestamptz;
    registered timestamptz;
begin
    if new.event is null or new.deleted_at is not null or new.message = '일정 확인' then
        return new;
    end if;
    select owner into strict employee from public.sales_events where id = new.event;
    if employee = new.reviewer then return new; end if;
    perform pg_advisory_xact_lock(hashtextextended(new.event::text, 0));
    registered := clock_timestamp();
    select n.batch_id, n.due_at into batch, deadline
    from private.calendar_feedback_receipts n
    join public.sales_reviews r on r.id = n.review_id
    where n.event_id = new.event and n.sender = new.reviewer and n.recipient = employee
      and n.read_at is null and r.deleted_at is null and n.due_at > registered
    order by n.due_at desc limit 1;
    insert into private.calendar_feedback_receipts
        (review_id,event_id,recipient,sender,batch_id,due_at)
    values (new.id,new.event,employee,new.reviewer,coalesce(batch,gen_random_uuid()),
            coalesce(deadline,registered + interval '60 seconds'));
    return new;
end;
$$;
revoke all on function private.calendar_feedback_enqueue() from public;
create trigger calendar_feedback_new after insert on public.sales_reviews
    for each row execute function private.calendar_feedback_enqueue();

-- The personal detail view supplies only the review IDs actually rendered.
create function public.calendar_feedback_read(p_event uuid, p_reviews uuid[])
returns void language plpgsql security definer set search_path = '' as $$
begin
    perform pg_advisory_xact_lock(hashtextextended(p_event::text, 0));
    update private.calendar_feedback_receipts set read_at = clock_timestamp()
    where recipient = auth.uid() and event_id = p_event
      and review_id = any(p_reviews) and read_at is null;
end;
$$;
revoke all on function public.calendar_feedback_read(uuid,uuid[]) from public,anon;
grant execute on function public.calendar_feedback_read(uuid,uuid[]) to authenticated;
commit;
