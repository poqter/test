create or replace function public.calendar_feedback_widget_month(first_day date,last_day date,p_team boolean default false)
returns jsonb language sql stable security invoker set search_path='' as $$
 with grouped as (
   select event_id,day,title,author,count(*) as count,max(created_at) as latest
   from public.calendar_feedback_inbox(true)
   group by event_id,day,title,author
 ), summary as (
   select coalesce(jsonb_agg(to_jsonb(g) - 'event_id' order by latest desc,event_id),'[]'::jsonb) as items from grouped g
 )
 select public.sales_widget_month(first_day,last_day,p_team)::jsonb ||
        jsonb_build_object('feedback_unread',jsonb_array_length(items)>0,'feedback_summary',items) from summary;
$$;
