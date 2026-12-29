-- WORKSPACE 4.4. Do not touch personal overrides, course permissions, or publishing.
-- Existing explicit restrictions take precedence over defaults, including the legacy reader switch.
update public.hwarang_permissions set default_granted=true, updated_at=now(),
 display_name=case permission_code when 'workspace.contract_image_excel' then '이관 DB정리' else display_name end
where permission_code in ('workspace.contract_image_excel','workspace.remodeling',
                          'workspace.comparison_tools','workspace.performance_management')
 and app_code='workspace' and is_active;

create or replace function public.get_hwarang_effective_permissions(p_user_id uuid)
returns table(permission_code text) language sql stable security definer set search_path = '' as $$
  select c.permission_code
  from public.profiles p cross join public.hwarang_permissions c
  left join public.hwarang_user_permissions u on u.user_id=p.id and u.permission_code=c.permission_code
  where p.id=p_user_id and p.is_active and c.is_active
    and ((p.role='super_admin' and c.permission_code<>'workspace.contract_image_excel')
         or coalesce(u.is_allowed,c.default_granted))
  order by c.sort_order,c.permission_code;
$$;
revoke all on function public.get_hwarang_effective_permissions(uuid) from public,anon,authenticated;
grant execute on function public.get_hwarang_effective_permissions(uuid) to service_role;

-- One optimistic, atomic save for app and feature changes. No profile writes.
create or replace function public.admin_save_workspace_access(
    p_actor uuid, p_target uuid, p_before jsonb, p_after jsonb
) returns boolean language plpgsql security invoker set search_path = '' as $$
declare
    k text;
    actual boolean;
    requested boolean;
    target_role text;
    app text;
    before_apps jsonb := '{}';
    after_apps jsonb := '{}';
    before_perms jsonb := '{}';
    after_perms jsonb := '{}';
begin
    -- Serialize with account edits and the legacy reader RPC in consistent user order.
    perform 1 from public.profiles where id in (p_actor,p_target) order by id for update;
    if not exists (select 1 from public.profiles where id=p_actor and is_active and role='super_admin')
      then raise exception 'SUPER_ADMIN_REQUIRED'; end if;
    select role into target_role from public.profiles where id=p_target and is_active;
    if not found then raise exception 'WORKSPACE_ACCESS_REQUIRED'; end if;
    if jsonb_typeof(p_before) is distinct from 'object' or jsonb_typeof(p_after) is distinct from 'object'
       or p_after='{}'::jsonb then raise exception 'INVALID_PERMISSION_CODE'; end if;
    if (select count(*) from jsonb_object_keys(p_before)) <> (select count(*) from jsonb_object_keys(p_after))
       then raise exception 'INVALID_PERMISSION_CODE'; end if;

    for k in select jsonb_object_keys(p_after) order by 1 loop
      if jsonb_typeof(p_before->k) is distinct from 'boolean' or jsonb_typeof(p_after->k) is distinct from 'boolean'
        then raise exception 'INVALID_PERMISSION_CODE'; end if;
      requested := (p_after->>k)::boolean;
      if k in ('app.workspace','app.calculator','app.academy') then
        app := substr(k,5);
        if p_actor=p_target and app='workspace' and not requested
          then raise exception 'CANNOT_DISABLE_OWN_WORKSPACE'; end if;
        select is_enabled into actual from public.hwarang_app_access
          where user_id=p_target and app_code=app for update;
        actual:=coalesce(actual,false);
        if actual<>(p_before->>k)::boolean then raise exception 'STALE_PERMISSION'; end if;
        if actual=requested then continue; end if;
        before_apps:=before_apps||jsonb_build_object(app,actual);
        after_apps:=after_apps||jsonb_build_object(app,requested);
        insert into public.hwarang_app_access(user_id,app_code,is_enabled) values(p_target,app,requested)
          on conflict(user_id,app_code) do update set is_enabled=excluded.is_enabled,updated_at=now();
      else
        if target_role='super_admin' and k<>'workspace.contract_image_excel'
          then raise exception 'INVALID_PERMISSION_CODE'; end if;
        perform 1 from public.hwarang_permissions where permission_code=k and is_active
          and (app_code in ('workspace','calculator') or (app_code='academy' and k='academy.assessment')) for share;
        if not found then raise exception 'INVALID_PERMISSION_CODE'; end if;
        select exists(select 1 from public.get_hwarang_effective_permissions(p_target) e
                      where e.permission_code=k) into actual;
        if actual<>(p_before->>k)::boolean then raise exception 'STALE_PERMISSION'; end if;
        if actual=requested then continue; end if;
        before_perms:=before_perms||jsonb_build_object(k,actual);
        after_perms:=after_perms||jsonb_build_object(k,requested);
        insert into public.hwarang_user_permissions(user_id,permission_code,is_allowed,updated_by)
          values(p_target,k,requested,p_actor)
          on conflict(user_id,permission_code) do update
          set is_allowed=excluded.is_allowed,updated_by=p_actor,updated_at=now();
      end if;
    end loop;
    if after_apps<>'{}'::jsonb or after_perms<>'{}'::jsonb then
      insert into public.hwarang_admin_audit_log(actor_user_id,target_user_id,action,details)
      values(p_actor,p_target,'account_permissions_updated',jsonb_build_object(
        'app_access',after_apps,'permissions',after_perms,
        'previous',jsonb_build_object('app_access',before_apps,'permissions',before_perms)));
    end if;
    return true;
end;
$$;
revoke all on function public.admin_save_workspace_access(uuid,uuid,jsonb,jsonb) from public,anon,authenticated;
grant execute on function public.admin_save_workspace_access(uuid,uuid,jsonb,jsonb) to service_role;

-- Already-open 4.3 forms must use the new effective default as well.
create or replace function public.admin_set_contract_image_excel(
    p_actor uuid, p_target uuid, p_expected boolean, p_enabled boolean
) returns boolean language plpgsql security invoker set search_path = '' as $$
begin
    if not exists(select 1 from public.hwarang_app_access where user_id=p_target and app_code='workspace' and is_enabled)
      then raise exception 'WORKSPACE_ACCESS_REQUIRED'; end if;
    perform public.admin_save_workspace_access(p_actor,p_target,
        jsonb_build_object('workspace.contract_image_excel',p_expected),
        jsonb_build_object('workspace.contract_image_excel',p_enabled));
    return p_enabled;
end;
$$;
revoke all on function public.admin_set_contract_image_excel(uuid,uuid,boolean,boolean) from public,anon,authenticated;
grant execute on function public.admin_set_contract_image_excel(uuid,uuid,boolean,boolean) to service_role;

-- Preview and commit use the same resolver. Null expected always means read only.
create or replace function public.admin_workspace_bulk_access(
    p_actor uuid, p_targets uuid[], p_patch jsonb, p_expected jsonb default null
) returns jsonb language plpgsql security invoker set search_path = '' as $$
declare
    uid uuid;
    k text;
    matrix jsonb := '{}';
    baseline jsonb;
    delta jsonb;
    user_count integer := 0;
    change_count integer := 0;
begin
    if not exists(select 1 from public.profiles where id=p_actor and role='super_admin' and is_active)
      then raise exception 'SUPER_ADMIN_REQUIRED'; end if;
    if cardinality(p_targets) is null or cardinality(p_targets)<1
       or (select count(distinct x) from unnest(p_targets) x)<>cardinality(p_targets)
       or jsonb_typeof(p_patch) is distinct from 'object' or p_patch='{}'::jsonb
      then raise exception 'INVALID_PERMISSION_CODE'; end if;
    if p_expected is not null then
      perform 1 from public.profiles where id=p_actor or id=any(p_targets) order by id for update;
      if not exists(select 1 from public.profiles where id=p_actor and role='super_admin' and is_active)
        then raise exception 'SUPER_ADMIN_REQUIRED'; end if;
    end if;
    if (select count(*) from public.profiles where id=any(p_targets) and role in ('user','admin') and is_active)
       <>cardinality(p_targets) then raise exception 'STALE_PERMISSION'; end if;
    for k in select jsonb_object_keys(p_patch) loop
      if jsonb_typeof(p_patch->k)<>'boolean' or (k not in ('app.workspace','app.calculator','app.academy')
        and not exists (select 1 from public.hwarang_permissions where permission_code=k and is_active
          and (app_code in ('workspace','calculator') or (app_code='academy' and k='academy.assessment'))))
        then raise exception 'INVALID_PERMISSION_CODE'; end if;
    end loop;
    for uid in select unnest(p_targets) order by 1 loop
      select jsonb_object_agg(keys.code,case when keys.code in ('app.workspace','app.calculator','app.academy')
                then coalesce(a.is_enabled,false) else ep.permission_code is not null end)
        into baseline from jsonb_object_keys(p_patch) keys(code)
        left join public.hwarang_app_access a on a.user_id=uid and keys.code='app.'||a.app_code
        left join public.get_hwarang_effective_permissions(uid) ep on ep.permission_code=keys.code;
      matrix:=matrix||jsonb_build_object(uid::text,baseline);
      select jsonb_object_agg(key,value) into delta from jsonb_each(p_patch)
        where value is distinct from baseline->key;
      if delta is not null then
        user_count:=user_count+1;
        change_count:=change_count+(select count(*) from jsonb_object_keys(delta));
      end if;
    end loop;
    if p_expected is not null then
      if p_expected is distinct from jsonb_build_object('before',matrix,'patch',p_patch)
        then raise exception 'STALE_PERMISSION'; end if;
      for uid in select unnest(p_targets) order by 1 loop
        baseline:=matrix->(uid::text);
        perform public.admin_save_workspace_access(p_actor,uid,baseline,p_patch);
      end loop;
    end if;
    return jsonb_build_object('before',matrix,'patch',p_patch,'changed_users',user_count,
                              'changes',change_count,'applied',p_expected is not null);
end;
$$;
revoke all on function public.admin_workspace_bulk_access(uuid,uuid[],jsonb,jsonb) from public,anon,authenticated;
grant execute on function public.admin_workspace_bulk_access(uuid,uuid[],jsonb,jsonb) to service_role;

