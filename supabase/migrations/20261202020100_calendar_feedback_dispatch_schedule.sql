begin;
create or replace function private.feedback_dispatch_invoke() returns bigint
language plpgsql security definer set search_path='' as $$
declare gateway text; worker_token text;
begin
 select decrypted_secret into strict gateway from vault.decrypted_secrets where name='feedback_dispatch_gateway_anon';
 select decrypted_secret into strict worker_token from vault.decrypted_secrets where name='calendar_feedback_worker_bearer';
 return net.http_post(url:='https://zaynrfzzrtuiherbhoee.supabase.co/functions/v1/calendar-feedback-dispatch',
   headers:=jsonb_build_object('Authorization','Bearer '||gateway,'X-Feedback-Worker',worker_token,'Content-Type','application/json'),body:='{}'::jsonb);
end; $$;
revoke all on function private.feedback_dispatch_invoke() from public,anon,authenticated;
create or replace function private.calendar_feedback_wake_if_due() returns bigint
language plpgsql security definer set search_path='' as $$
begin
 if private.calendar_feedback_delivery_due() then return private.feedback_dispatch_invoke(); end if;
 return null;
end; $$;
-- At most one active timer; registration and teardown take the same lock.
create function private.feedback_dispatch_tick() returns void language plpgsql security definer set search_path='' as $$
begin
 perform pg_advisory_xact_lock(hashtextextended('feedback-dispatch-timer',0));
 if private.calendar_feedback_delivery_due() then
   if not exists(select from net.http_request_queue where url='https://zaynrfzzrtuiherbhoee.supabase.co/functions/v1/calendar-feedback-dispatch') then
     perform private.calendar_feedback_wake_if_due();
   end if;
 elsif not exists(select from private.calendar_feedback_receipts where read_at is null and due_at>now()) then
   perform cron.unschedule(jobid) from cron.job where jobname='calendar-feedback-delivery';
 end if;
end; $$;
create function private.feedback_dispatch_arm() returns trigger language plpgsql security definer set search_path='' as $$
begin
 perform pg_advisory_xact_lock(hashtextextended('feedback-dispatch-timer',0));
 if not exists(select from cron.job where jobname='calendar-feedback-delivery') then
   perform cron.schedule('calendar-feedback-delivery','10 seconds','select private.feedback_dispatch_tick()');
 end if;
 return new;
end; $$;
revoke all on function private.feedback_dispatch_tick(),private.feedback_dispatch_arm() from public,anon,authenticated;
create trigger feedback_dispatch_arm after insert on private.calendar_feedback_receipts
 for each row execute function private.feedback_dispatch_arm();
commit;
