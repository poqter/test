begin;
create table private.feedback_push_identity(singleton boolean primary key check(singleton),jwk jsonb not null,public_key text not null);
create table private.feedback_push_devices(endpoint text primary key,owner_id uuid not null references public.profiles(id) on delete cascade);
create index feedback_push_owner on private.feedback_push_devices(owner_id);
create table private.feedback_push_tickets(ticket uuid primary key default gen_random_uuid(),owner_id uuid not null unique references public.profiles(id) on delete cascade,expires_at timestamptz not null);
create function public.feedback_push_identity(p_jwk jsonb,p_public text) returns jsonb language plpgsql security definer set search_path='' as $$
begin
 insert into private.feedback_push_identity values(true,p_jwk,p_public) on conflict do nothing;
 return(select jsonb_build_object('private',jwk,'public',public_key) from private.feedback_push_identity);
end; $$;
create function public.feedback_push_enroll() returns jsonb language plpgsql security definer set search_path='' as $$
declare t uuid; k text;
begin
 if not exists(select from public.profiles where id=auth.uid() and is_active) then raise exception 'Login required'; end if;
 select public_key into strict k from private.feedback_push_identity;
 insert into private.feedback_push_tickets(owner_id,expires_at) values(auth.uid(),now()+interval '5 minutes')
 on conflict(owner_id) do update set ticket=gen_random_uuid(),expires_at=excluded.expires_at returning ticket into t;
 return jsonb_build_object('ticket',t,'key',k);
end; $$;
create function public.feedback_push_register(p_ticket uuid,p_endpoint text) returns boolean language plpgsql security definer set search_path='' as $$
declare employee uuid;
begin
 if length(p_endpoint)>3000 or p_endpoint !~ '^https://(fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|web\.push\.apple\.com)/[A-Za-z0-9_:/%?&=.+-]+$' then return false; end if;
 delete from private.feedback_push_tickets where ticket=p_ticket and expires_at>now() returning owner_id into employee;
 if employee is null then return false; end if;
 insert into private.feedback_push_devices values(p_endpoint,employee) on conflict(endpoint) do update set owner_id=excluded.owner_id;
 return true;
end; $$;
create function public.feedback_dispatch_authorized(p_bearer text) returns boolean language sql security definer set search_path='' as $$
 select exists(select from vault.decrypted_secrets where name='calendar_feedback_worker_bearer' and decrypted_secret=p_bearer);
$$;
create function public.feedback_dispatch_due() returns table(batch uuid,channel text) language sql stable security definer set search_path='' as $$
 select n.batch_id,c.kind from private.calendar_feedback_receipts n
 join public.sales_reviews r on r.id=n.review_id and r.deleted_at is null
 join public.sales_events e on e.id=n.event_id and e.owner=n.recipient and e.deleted_at is null
 join public.profiles p on p.id=n.recipient and p.is_active
 cross join (values ('kakao'),('push')) c(kind)
 where n.due_at<=now() and n.due_at>now()-interval '1 day' and n.read_at is null
 and not exists(select from private.calendar_feedback_deliveries d where d.batch_id=n.batch_id and d.channel=c.kind)
 and case c.kind when 'push' then exists(select from private.feedback_push_devices where owner_id=n.recipient)
 else exists(select from public.kakao_multi_connections k where k.owner_id=n.recipient and k.status='connected' and k.talk_message_granted)
 and not exists(select from private.calendar_feedback_preferences where owner_id=n.recipient and not enabled)
 and not exists(select from public.kakao_multi_preferences where owner_id=n.recipient and admin_paused)
 end group by n.batch_id,c.kind order by min(n.due_at),n.batch_id,c.kind limit 24;
$$;
create or replace function private.calendar_feedback_delivery_due() returns boolean language sql stable security definer set search_path='' as $$
 select exists(select from public.feedback_dispatch_due());
$$;
create function public.feedback_dispatch_context(p_attempt uuid) returns jsonb language plpgsql security definer set search_path='' as $$
declare d record;
begin
 select n.recipient,x.channel into d from private.calendar_feedback_deliveries x join private.calendar_feedback_receipts n using(batch_id)
 join public.sales_reviews r on r.id=n.review_id and r.deleted_at is null join public.sales_events e on e.id=n.event_id and e.owner=n.recipient and e.deleted_at is null
 join public.profiles p on p.id=n.recipient and p.is_active
 where x.attempt_id=p_attempt and x.state='claimed' and n.read_at is null limit 1;
 if not found then return null; end if;
 if d.channel='push' then return(select jsonb_agg(endpoint) from private.feedback_push_devices where owner_id=d.recipient); end if;
 if exists(select from private.calendar_feedback_preferences where owner_id=d.recipient and not enabled)
 or exists(select from public.kakao_multi_preferences where owner_id=d.recipient and admin_paused) then return null; end if;
 return(select jsonb_build_object('encrypted_tokens',encrypted_tokens,'generation',generation)
 from public.kakao_multi_connections where owner_id=d.recipient and status='connected' and talk_message_granted);
end; $$;
create function public.feedback_dispatch_finish(p_attempt uuid,p_state text,p_expired text[] default '{}') returns void language plpgsql security definer set search_path='' as $$
begin
 if p_state not in ('accepted','uncertain','failed','skipped') then raise exception 'Invalid status'; end if;
 delete from private.feedback_push_devices dev where dev.endpoint=any(p_expired) and exists(select from private.calendar_feedback_deliveries d
 join private.calendar_feedback_receipts n using(batch_id) where d.attempt_id=p_attempt and d.channel='push' and n.recipient=dev.owner_id);
 update private.calendar_feedback_deliveries set state=p_state where attempt_id=p_attempt and state='claimed';
end; $$;
revoke all on function public.feedback_push_identity(jsonb,text),public.feedback_dispatch_authorized(text),public.feedback_dispatch_due(),public.feedback_dispatch_context(uuid),public.feedback_dispatch_finish(uuid,text,text[]),public.feedback_push_register(uuid,text),public.feedback_push_enroll() from public,anon,authenticated;
grant execute on function public.feedback_push_enroll() to authenticated;
grant execute on function public.feedback_push_register(uuid,text) to authenticated,anon;
grant execute on function public.feedback_push_identity(jsonb,text),public.feedback_dispatch_authorized(text),public.feedback_dispatch_due(),public.feedback_dispatch_context(uuid),public.feedback_dispatch_finish(uuid,text,text[]) to service_role;
commit;
