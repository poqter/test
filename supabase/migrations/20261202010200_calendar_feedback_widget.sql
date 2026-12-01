begin;
create function public.calendar_feedback_widget_month(first_day date,last_day date,p_team boolean default false)
returns jsonb language sql stable security invoker set search_path='' as $$
    select public.sales_widget_month(first_day,last_day,p_team)::jsonb ||
           jsonb_build_object('feedback_unread',exists(select 1 from public.calendar_feedback_inbox(true)));
$$;
revoke all on function public.calendar_feedback_widget_month(date,date,boolean) from public,anon;
grant execute on function public.calendar_feedback_widget_month(date,date,boolean) to authenticated;
commit;
