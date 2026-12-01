begin;
create index calendar_feedback_unread_recipient on private.calendar_feedback_receipts(recipient, batch_id) where read_at is null;
create index calendar_feedback_reply_unread_recipient on private.calendar_feedback_replies(recipient) where read_at is null;

create function public.calendar_feedback_badge(p_include_replies boolean default true)
returns boolean language sql stable security definer set search_path='' as $$
 select exists(select 1 from private.calendar_feedback_receipts n
   join public.sales_reviews r on r.id=n.review_id and r.deleted_at is null
   join public.sales_events e on e.id=n.event_id and e.deleted_at is null and e.owner=n.recipient
   where n.recipient=auth.uid() and n.read_at is null)
 or (p_include_replies and exists(select 1 from private.calendar_feedback_replies a
   join public.sales_reviews r on r.id=a.review_id and r.deleted_at is null
   join public.sales_events e on e.id=r.event and e.deleted_at is null
   where a.recipient=auth.uid() and a.read_at is null));
$$;

create or replace function public.calendar_feedback_widget_month(first_day date,last_day date,p_team boolean default false)
returns jsonb language sql stable security invoker set search_path='' as $$
 select public.sales_widget_month(first_day,last_day,p_team)::jsonb ||
        jsonb_build_object('feedback_unread',public.calendar_feedback_badge(false));
$$;

create function public.calendar_feedback_feed(p_unread boolean,p_compact boolean)
returns jsonb language sql stable security invoker set search_path='' as $$
 with items as (
   select f.*,false as is_reply from public.calendar_feedback_inbox(p_unread or p_compact) f
   union all select * from public.calendar_feedback_reply_inbox(p_unread or p_compact)
 ), recent as (
   select batch_id from items group by batch_id order by max(created_at) desc,batch_id limit 3
 )
 select coalesce(jsonb_agg(to_jsonb(i) order by created_at desc,review_id),'[]'::jsonb)
 from items i where not p_compact or i.batch_id in (select batch_id from recent);
$$;

create function public.calendar_feedback_mark_seen(p_event uuid,p_reviews uuid[],p_reply boolean)
returns boolean language plpgsql security invoker set search_path='' as $$
begin
 if p_reply then perform public.calendar_feedback_reply_read(p_reviews);
 else perform public.calendar_feedback_read(p_event,p_reviews); end if;
 return public.calendar_feedback_badge(true);
end;
$$;

create function public.feedback_kakao_my_status() returns jsonb language sql security invoker set search_path='' as $$
 select public.kakao_my_status() || jsonb_build_object('feedback_enabled',public.calendar_feedback_preference(auth.uid()));
$$;
create function public.feedback_kakao_super_admin_list() returns jsonb language sql security invoker set search_path='' as $$
 select coalesce(jsonb_agg(row_data || jsonb_build_object('feedback_enabled',public.calendar_feedback_preference((row_data->>'owner_id')::uuid)) order by seq),'[]'::jsonb)
 from jsonb_array_elements(public.kakao_super_admin_list()) with ordinality as members(row_data,seq);
$$;
revoke all on function public.calendar_feedback_badge(boolean),public.calendar_feedback_feed(boolean,boolean),
 public.calendar_feedback_mark_seen(uuid,uuid[],boolean),public.feedback_kakao_my_status(),public.feedback_kakao_super_admin_list() from public,anon;
grant execute on function public.calendar_feedback_badge(boolean),public.calendar_feedback_feed(boolean,boolean),
 public.calendar_feedback_mark_seen(uuid,uuid[],boolean),public.feedback_kakao_my_status(),public.feedback_kakao_super_admin_list() to authenticated;

-- No remote calls or log queries in the eligibility check.
create function private.calendar_feedback_delivery_due() returns boolean
language sql stable security definer set search_path='' as $$
 select exists (
   select 1 from private.calendar_feedback_receipts n
   join public.sales_reviews r on r.id=n.review_id and r.deleted_at is null
   join public.sales_events e on e.id=n.event_id and e.deleted_at is null and e.owner=n.recipient
   join public.profiles p on p.id=n.recipient and p.is_active
   cross join (values ('kakao'),('push')) as channels(channel)
   where n.read_at is null and n.due_at<=now()
     and not exists(select 1 from private.calendar_feedback_deliveries d where d.batch_id=n.batch_id and d.channel=channels.channel)
     and (channels.channel<>'kakao' or not exists(select 1 from private.calendar_feedback_preferences f where f.owner_id=n.recipient and not f.enabled))
 );
$$;
revoke all on function private.calendar_feedback_delivery_due() from public,anon,authenticated;

create function private.calendar_feedback_wake_if_due() returns bigint
language plpgsql security definer set search_path='' as $$
declare bearer text;
begin
 if not private.calendar_feedback_delivery_due() then return null; end if;
 select decrypted_secret into bearer from vault.decrypted_secrets where name='calendar_feedback_worker_bearer';
 if bearer is null then return null; end if;
 return net.http_post(url:='https://zaynrfzzrtuiherbhoee.supabase.co/functions/v1/calendar-feedback-dispatch',headers:=jsonb_build_object('Authorization','Bearer '||bearer,'Content-Type','application/json'),body:='{}'::jsonb);
end;
$$;
revoke all on function private.calendar_feedback_wake_if_due() from public,anon,authenticated;
commit;
