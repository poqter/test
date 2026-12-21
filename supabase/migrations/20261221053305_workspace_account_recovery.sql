-- Service-only receipts. Existing Auth password storage, the credential epoch,
-- device revocation and launch ticket cleanup in migrations 19/30 stay in place.
alter table public.hwarang_account_recovery_audit
    add column action_code text not null default 'legacy_email'
        check (action_code in ('legacy_email','temporary','email','resend')),
    add column reason_code text check (reason_code in ('forgot','lost_email','wrong_email','expired')),
    add column status text not null default 'legacy'
        check (status in ('legacy','pending','applied','failed')),
    add column mail_status text check (mail_status in ('requested','failed','unknown')),
    add column applied_at timestamptz,
    add column closed_at timestamptz,
    add column expires_at timestamptz,
    add column temporary_key uuid;
create index hwarang_recovery_target_time on public.hwarang_account_recovery_audit(target_id,created_at desc);
create unique index hwarang_one_active_temporary on public.hwarang_account_recovery_audit(target_id)
    where action_code='temporary' and status='applied' and closed_at is null;
revoke all on public.hwarang_account_recovery_audit from public, anon, authenticated;
grant update (status,mail_status,temporary_key) on public.hwarang_account_recovery_audit to service_role;

-- The per-issue random key is visible only to the backend. It is NOT the temporary
-- password. Neither the administrator input nor its verifier goes in the audit log.
create function public.begin_hwarang_recovery(
    p_request uuid, p_actor uuid, p_target uuid, p_login text,
    p_action text, p_method text, p_reason text
) returns jsonb language plpgsql security invoker set search_path='' as $$
declare
    k uuid;
    t timestamptz := clock_timestamp();
begin
    perform 1 from public.profiles p join public.hwarang_app_access a on a.user_id=p.id
      where p.id=p_actor and p.is_active and p.role='super_admin'
        and a.app_code='workspace' and a.is_enabled for share of p,a;
    if not found then raise exception 'SUPER_ADMIN_REQUIRED'; end if;
    if p_target=p_actor or p_request is null or p_action is null or p_action not in ('temporary','email','resend')
       or p_reason is null then raise exception 'INVALID_RECOVERY'; end if;
    perform 1 from public.profiles p join public.hwarang_app_access a on a.user_id=p.id
      where p.id=p_target and p.is_active and p.login_id=p_login
        and a.app_code='workspace' and a.is_enabled for update of p;
    if not found then raise exception 'WORKSPACE_ACCESS_REQUIRED'; end if;
    if exists (select 1 from public.hwarang_account_recovery_audit where id=p_request) then
        raise exception 'RECOVERY_ALREADY_SUBMITTED';
    end if;
    if exists (select 1 from public.hwarang_account_recovery_audit
               where target_id=p_target and (created_at>t-interval '5 seconds'
                 or (status='pending' and created_at>t-interval '2 minutes')
                 or (p_action='resend' and mail_status is not null and created_at>t-interval '60 seconds'))) then
        raise exception 'RECOVERY_IN_PROGRESS';
    end if;
    update public.hwarang_account_recovery_audit set status='failed',temporary_key=null
        where target_id=p_target and status='pending';
    if p_action='temporary' then k:=gen_random_uuid(); end if;
    insert into public.hwarang_account_recovery_audit
        (id,actor_id,target_id,verification_method,action_code,reason_code,status,created_at,temporary_key)
    values(p_request,p_actor,p_target,p_method,p_action,p_reason,'pending',t,k);
    return jsonb_build_object('id',p_request,'temporary_key',k);
end $$;
revoke all on function public.begin_hwarang_recovery(uuid,uuid,uuid,text,text,text,text) from public,anon,authenticated;
grant execute on function public.begin_hwarang_recovery(uuid,uuid,uuid,text,text,text,text) to service_role;

-- Auth writes the credential and the application metadata in separate statements
-- of the SAME transaction. Inspect the final marker at commit, never user metadata.
-- Only an active server reservation may accompany a new marker. A later normal
-- password change (including email recovery) retires the previous issuance.
create function private.finish_hwarang_recovery() returns trigger
language plpgsql security definer set search_path='' as $$
declare
    marker text;
    rec public.hwarang_account_recovery_audit%rowtype;
    t timestamptz := clock_timestamp();
    password_changed boolean := new.encrypted_password is distinct from old.encrypted_password;
begin
    if password_changed then
        update public.hwarang_account_recovery_audit set closed_at=t,temporary_key=null
          where target_id=new.id and action_code='temporary' and status='applied' and closed_at is null;
    end if;
    select u.raw_app_meta_data->>'hw_recovery_receipt' into marker from auth.users u where u.id=new.id;
    if marker is null or marker is not distinct from (old.raw_app_meta_data->>'hw_recovery_receipt') then
        return null;
    end if;
    select * into rec from public.hwarang_account_recovery_audit
        where id=marker::uuid and target_id=new.id and status='pending'
        and created_at>t-interval '2 minutes' for update;
    if not found or rec.actor_id=new.id
       or (password_changed and rec.action_code<>'temporary')
       or (not password_changed and rec.action_code<>'email')
       or not exists (select 1 from public.profiles p join public.hwarang_app_access a on a.user_id=p.id
          where p.id=rec.actor_id and p.role='super_admin' and p.is_active and a.app_code='workspace' and a.is_enabled)
       or not exists (select 1 from public.profiles p join public.hwarang_app_access a on a.user_id=p.id
          where p.id=new.id and p.is_active and a.app_code='workspace' and a.is_enabled) then
        raise exception 'INVALID_RECOVERY_RECEIPT';
    end if;
    update public.hwarang_account_recovery_audit set status='applied',applied_at=t,
        expires_at=case when password_changed then t+interval '24 hours' end
        where id=rec.id;
    return null;
end $$;
revoke all on function private.finish_hwarang_recovery() from public,anon,authenticated;
create constraint trigger hwarang_finish_recovery after update of encrypted_password,email on auth.users
    deferrable initially deferred for each row
    when (new.encrypted_password is distinct from old.encrypted_password or new.email is distinct from old.email)
    execute function private.finish_hwarang_recovery();

-- Keep the existing three-request normal login. The widget and older clients
-- never receive this key and cannot turn a temporary input into a full login.
create function public.hwarang_login_with_recovery(p_login_id text)
returns table (user_id uuid,auth_email text,is_active boolean,temporary_key uuid,temporary_until timestamptz)
language sql stable security invoker set search_path='' as $$
    select b.user_id,b.auth_email,b.is_active,r.temporary_key,r.expires_at
    from public.get_hwarang_login_bootstrap(p_login_id) b
    left join public.hwarang_account_recovery_audit r on r.target_id=b.user_id
        and r.action_code='temporary' and r.status='applied' and r.closed_at is null;
$$;
revoke all on function public.hwarang_login_with_recovery(text) from public,anon,authenticated;
grant execute on function public.hwarang_login_with_recovery(text) to service_role;

-- A cached pre-reset session must not create a new launch ticket while a
-- replacement password is pending, even from an older app instance.
create function private.hwarang_guard_recovery_ticket() returns trigger
language plpgsql security definer set search_path='' as $$
begin
    if exists(select 1 from public.hwarang_account_recovery_audit where target_id=new.user_id
       and action_code='temporary' and status='applied' and closed_at is null) then
        raise exception 'PASSWORD_CHANGE_REQUIRED';
    end if;
    return new;
end $$;
revoke all on function private.hwarang_guard_recovery_ticket() from public,anon,authenticated;
create trigger hwarang_guard_recovery_ticket before insert on public.hwarang_app_launch_tickets
    for each row execute function private.hwarang_guard_recovery_ticket();
