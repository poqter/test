begin;
create table private.calendar_feedback_replies (
    id uuid primary key,
    review_id uuid not null references public.sales_reviews(id) on delete cascade,
    author uuid not null references public.profiles(id),
    recipient uuid not null references public.profiles(id),
    message text not null check(length(trim(message)) between 1 and 4000),
    created_at timestamptz not null default clock_timestamp(),
    read_at timestamptz
);
create index calendar_feedback_reply_inbox on private.calendar_feedback_replies(recipient,created_at desc);
create function public.calendar_feedback_reply(p_id uuid,p_review uuid,p_message text) returns void
language plpgsql security definer set search_path='' as $$
begin
    insert into private.calendar_feedback_replies(id,review_id,author,recipient,message)
    select p_id,r.id,auth.uid(),r.reviewer,trim(p_message) from public.sales_reviews r
    join public.sales_events e on e.id=r.event
    where r.id=p_review and r.deleted_at is null and e.deleted_at is null
      and e.owner=auth.uid() and r.reviewer<>auth.uid() and r.message<>'일정 확인'
    on conflict(id) do nothing;
    if not exists(select 1 from private.calendar_feedback_replies
                  where id=p_id and author=auth.uid() and review_id=p_review and message=trim(p_message))
    then raise exception 'Reply unavailable'; end if;
end;
$$;
create function public.calendar_feedback_reply_inbox(p_unread boolean)
returns table(review_id uuid,event_id uuid,batch_id uuid,day date,title text,author text,
              message text,created_at timestamptz,unread boolean,is_reply boolean)
language sql stable security definer set search_path='' as $$
    select a.id,e.id,a.id,e.day,e.title,p.display_name::text,a.message,a.created_at,a.read_at is null,true
    from private.calendar_feedback_replies a join public.sales_reviews r on r.id=a.review_id
    join public.sales_events e on e.id=r.event join public.profiles p on p.id=a.author
    where a.recipient=auth.uid() and e.deleted_at is null and r.deleted_at is null
      and (not p_unread or a.read_at is null) order by a.created_at desc;
$$;
create function public.calendar_feedback_reply_read(p_ids uuid[]) returns void
language sql security definer set search_path='' as $$
    update private.calendar_feedback_replies set read_at=clock_timestamp()
    where recipient=auth.uid() and id=any(p_ids) and read_at is null;
$$;
create function public.calendar_feedback_managed(p_unit uuid)
returns table(review_id uuid,event_id uuid,day date,title text,author text,employee text,message text,created_at timestamptz)
language sql stable security definer set search_path='' as $$
    select r.id,e.id,e.day,e.title,p.display_name::text,m.display_name::text,r.message,r.created_at
    from public.sales_reviews r join public.sales_events e on e.id=r.event
    join public.profiles p on p.id=r.reviewer join public.profiles m on m.id=e.owner
    where exists(select 1 from public.profiles a where a.id=auth.uid() and a.role='super_admin' and a.is_active)
      and p.position_code='branch_manager' and p.organization_unit_id=p_unit and e.unit=p_unit
      and m.organization_unit_id=p_unit and r.deleted_at is null and e.deleted_at is null and r.message<>'일정 확인'
    order by r.created_at desc;
$$;
revoke all on function public.calendar_feedback_reply(uuid,uuid,text),public.calendar_feedback_reply_inbox(boolean),
 public.calendar_feedback_reply_read(uuid[]), public.calendar_feedback_managed(uuid) from public,anon;
grant execute on function public.calendar_feedback_reply(uuid,uuid,text),public.calendar_feedback_reply_inbox(boolean),
 public.calendar_feedback_reply_read(uuid[]), public.calendar_feedback_managed(uuid) to authenticated;
commit;
