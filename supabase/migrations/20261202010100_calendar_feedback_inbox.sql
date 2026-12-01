begin;
create function public.calendar_feedback_inbox(p_unread boolean default false)
returns table(review_id uuid,event_id uuid,batch_id uuid,day date,title text,
              author text,message text,created_at timestamptz,unread boolean)
language sql stable security definer set search_path='' as $$
    select r.id,e.id,coalesce(n.batch_id,r.id),e.day,e.title,p.display_name::text,
           r.message,r.created_at,(n.review_id is not null and n.read_at is null)
    from public.sales_events e
    join public.sales_reviews r on r.event=e.id
    join public.profiles p on p.id=r.reviewer
    left join private.calendar_feedback_receipts n on n.review_id=r.id and n.recipient=auth.uid()
    where e.owner=auth.uid() and e.deleted_at is null and r.deleted_at is null
      and r.message <> '일정 확인' and r.reviewer <> auth.uid()
      and (not p_unread or (n.review_id is not null and n.read_at is null))
    order by r.created_at desc,r.id desc;
$$;
revoke all on function public.calendar_feedback_inbox(boolean) from public,anon;
grant execute on function public.calendar_feedback_inbox(boolean) to authenticated;
commit;
