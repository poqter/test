-- Version 4.5. Each child inherits the former grant until explicitly set.
-- No changes to staff, individual grants, briefing rights, or previous audit rows.
insert into public.hwarang_permissions
 (permission_code,app_code,group_label,display_name,description,sort_order,default_granted) values
 ('workspace.menu_image_to_pdf','workspace','업무 메뉴','PDF·이미지 도구','메뉴 이용 권한',121,true),
 ('workspace.menu_deposit_vs_shortpay','workspace','업무 메뉴','적금 vs 단기납','메뉴 이용 권한',122,true),
 ('workspace.menu_renewal_vs_nonrenewal','workspace','업무 메뉴','갱신 vs 비갱신','메뉴 이용 권한',123,true),
 ('workspace.menu_analyzer','workspace','업무 메뉴','보장 분석 도우미','메뉴 이용 권한',124,true),
 ('workspace.menu_silson_estimate','workspace','업무 메뉴','실손 예상금 계산기','메뉴 이용 권한',125,true),
 ('workspace.menu_silson_generation_comparison','workspace','업무 메뉴','실손보험 세대 비교','메뉴 이용 권한',126,true),
 ('workspace.menu_comparison_builder','workspace','업무 메뉴','고객용 비교표 제작기','메뉴 이용 권한',127,true),
 ('workspace.menu_product_compare','workspace','업무 메뉴','상품자료 비교','메뉴 이용 권한',128,true),
 ('workspace.menu_coverage_proposal','workspace','업무 메뉴','보험 보장비교 제안 보고서','메뉴 이용 권한',129,false),
 ('workspace.menu_insurance_claim_guide','workspace','업무 메뉴','보험금 청구 가이드','메뉴 이용 권한',130,true),
 ('workspace.menu_surgery_search','workspace','업무 메뉴','수술명·수술종별 검색','메뉴 이용 권한',131,true),
 ('workspace.menu_convention','workspace','업무 메뉴','컨벤션 계산기','메뉴 이용 권한',132,true),
 ('workspace.menu_summer','workspace','업무 메뉴','썸머 계산기','메뉴 이용 권한',133,true),
 ('workspace.menu_manager_results','workspace','업무 메뉴','매니저 업적 환산','메뉴 이용 권한',134,true),
 ('workspace.menu_commission_calculator','workspace','업무 메뉴','수수료 계산기','메뉴 이용 권한',135,true);

create or replace function public.get_hwarang_effective_permissions(p_user_id uuid)
returns table(permission_code text) language sql stable security definer set search_path = '' as $$
  select c.permission_code
  from public.profiles p cross join public.hwarang_permissions c
  left join public.hwarang_user_permissions u on u.user_id=p.id and u.permission_code=c.permission_code
  left join (values
    ('workspace.menu_deposit_vs_shortpay','workspace.comparison_tools'),
    ('workspace.menu_renewal_vs_nonrenewal','workspace.comparison_tools'),
    ('workspace.menu_analyzer','workspace.coverage_analysis'),
    ('workspace.menu_silson_estimate','workspace.coverage_analysis'),
    ('workspace.menu_silson_generation_comparison','workspace.coverage_analysis'),
    ('workspace.menu_comparison_builder','workspace.customer_materials'),
    ('workspace.menu_product_compare','workspace.customer_materials'),
    ('workspace.menu_insurance_claim_guide','workspace.customer_materials'),
    ('workspace.menu_image_to_pdf','workspace.customer_materials'),
    ('workspace.menu_surgery_search','workspace.customer_materials'),
    ('workspace.menu_convention','workspace.performance_basic'),
    ('workspace.menu_summer','workspace.performance_basic'),
    ('workspace.menu_manager_results','workspace.performance_management'),
    ('workspace.menu_commission_calculator','workspace.performance_management')
  ) as link(code,parent_code) on c.permission_code=link.code
  left join public.hwarang_permissions parent on parent.permission_code=link.parent_code
  left join public.hwarang_user_permissions prev on prev.user_id=p.id and prev.permission_code=link.parent_code
  where p.id=p_user_id and p.is_active and c.is_active
    and case when c.permission_code='workspace.menu_coverage_proposal'
             then p.role='super_admin' and coalesce(u.is_allowed,true)
             when p.role='super_admin' and c.permission_code<>'workspace.contract_image_excel' then true
             when link.code is not null then coalesce(u.is_allowed,parent.is_active and coalesce(prev.is_allowed,parent.default_granted),false)
             else coalesce(u.is_allowed,c.default_granted) end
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
        if (target_role='super_admin' and k not in ('workspace.contract_image_excel','workspace.menu_coverage_proposal'))
           or (target_role<>'super_admin' and k='workspace.menu_coverage_proposal')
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

-- Only ordinary menu cells can be edited via the grid. The review document is personal and super-only.
create or replace function public.workspace_editable_keys45()
returns text[] language sql immutable security invoker set search_path='' as $$
  select array[
    'academy.assessment',
    'app.calculator',
    'workspace.briefing',
    'workspace.consultation',
    'workspace.contract_image_excel',
    'workspace.menu_analyzer',
    'workspace.menu_commission_calculator',
    'workspace.menu_comparison_builder',
    'workspace.menu_convention',
    'workspace.menu_deposit_vs_shortpay',
    'workspace.menu_image_to_pdf',
    'workspace.menu_insurance_claim_guide',
    'workspace.menu_manager_results',
    'workspace.menu_product_compare',
    'workspace.menu_renewal_vs_nonrenewal',
    'workspace.menu_silson_estimate',
    'workspace.menu_silson_generation_comparison',
    'workspace.menu_summer',
    'workspace.menu_surgery_search',
    'workspace.official_resources',
    'workspace.remodeling',
    'workspace.sales_activity'
  ]::text[];
$$;
revoke all on function public.workspace_editable_keys45() from public,anon,authenticated;
grant execute on function public.workspace_editable_keys45() to service_role;

-- A single, read-only response. Do not include email, session data or non-menu audit details.
create or replace function public.admin_workspace_directory45(p_actor uuid)
returns jsonb language plpgsql stable security invoker set search_path='' as $$
declare
    result jsonb;
    allowed text[] := public.workspace_editable_keys45();
begin
    if not exists(select 1 from public.profiles where id=p_actor and is_active and role='super_admin')
        then raise exception 'SUPER_ADMIN_REQUIRED'; end if;
    with people as (
      select v.user_id as uid,v.display_name as name,v.login_id as login,
             v.position_name as position,v.workspace_access as workspace,v.academy_access as academy,
             case when org.unit_type='head_unit' then org.name else up.name end as head,
             case when org.unit_type='branch' then org.name end as branch,
             coalesce(case when org.unit_type='head_unit' then org.id else up.id end::text,'') as head_id,
             case when org.unit_type='branch' then org.id::text end as branch_id,
             case when v.position_code='team_leader' then v.user_id else leader.user_id end as team_id,
             case when v.position_code='team_leader' then v.display_name else leader.display_name end as team,
             array(select e.permission_code from public.get_hwarang_effective_permissions(v.user_id) e
                   where e.permission_code=any(allowed)
                   union all select 'app.calculator' where v.calculator_access) as permissions
        from public.profiles_admin_view v
        left join public.organization_units org on org.id=v.organization_unit_id
        left join public.organization_units up on up.id=org.parent_id and up.unit_type='head_unit'
        left join public.sales_team_assignments t on t.member=v.user_id
        left join public.profiles_admin_view leader on leader.user_id=t.leader and leader.is_active
             and leader.position_code='team_leader' and leader.organization_unit_id=v.organization_unit_id
        where v.is_active and v.system_role_code in ('user','admin')
    ), logs as (
      select l.id::text as id,l.target_user_id as uid,l.created_at as at_time,
          l.details->'previous'->'permissions' || case when l.details->'previous'->'app_access' ? 'calculator'
             then jsonb_build_object('app.calculator',l.details->'previous'->'app_access'->'calculator')
             else '{}'::jsonb end as orig,
          l.details->'permissions' || case when l.details->'app_access' ? 'calculator'
             then jsonb_build_object('app.calculator',l.details->'app_access'->'calculator')
             else '{}'::jsonb end as dest,
          not exists(select 1 from public.hwarang_admin_audit_log newer
            where newer.target_user_id=l.target_user_id and newer.action=l.action
            and newer.created_at>=l.created_at and newer.id<>l.id) as latest
        from public.hwarang_admin_audit_log l join people p on p.uid=l.target_user_id
        where l.action='account_permissions_updated' and l.details ? 'previous'
        order by l.created_at desc limit 100
    ), history as (
        select id,uid,at_time,latest,x.orig as before,x.dest as after from logs l
        cross join lateral (select jsonb_object_agg(k,l.orig->k) orig,jsonb_object_agg(k,l.dest->k) dest
          from jsonb_object_keys(l.dest) k where k=any(allowed)
          and jsonb_typeof(l.orig->k)='boolean' and jsonb_typeof(l.dest->k)='boolean'
          and l.dest->k<>l.orig->k) x where x.orig is not null
    )
    select jsonb_build_object('users',coalesce((select jsonb_agg(to_jsonb(p) order by p.head,p.branch,p.name,p.uid) from people p),'[]'),
             'history',coalesce((select jsonb_agg(to_jsonb(h) order by h.at_time desc) from history h),'[]'))
      into result;
    return result;
end;
$$;
revoke all on function public.admin_workspace_directory45(uuid) from public,anon,authenticated;
grant execute on function public.admin_workspace_directory45(uuid) to service_role;

-- Lock accounts once in deterministic order. Fail the whole transaction on any stale cell.
create or replace function public.admin_commit_menu_edits(p_actor uuid,p_rows jsonb)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare
    allowed text[] := public.workspace_editable_keys45();
    targets uuid[];
    item jsonb;
    uid uuid;
    k text;
    n integer := 0;
    changes integer := 0;
    undo jsonb;
begin
    if not exists(select 1 from public.profiles where id=p_actor and is_active and role='super_admin')
      then raise exception 'SUPER_ADMIN_REQUIRED'; end if;
    if jsonb_typeof(p_rows) is distinct from 'array' or jsonb_array_length(p_rows) not between 1 and 500
      then raise exception 'INVALID_PERMISSION_CODE'; end if;
    select array_agg(distinct (r->>'uid')::uuid) into targets from jsonb_array_elements(p_rows) r;
    if cardinality(targets)<>jsonb_array_length(p_rows) then raise exception 'INVALID_PERMISSION_CODE'; end if;
    perform 1 from public.profiles where id=p_actor or id=any(targets) order by id for update;
    if not exists(select 1 from public.profiles where id=p_actor and is_active and role='super_admin')
      then raise exception 'SUPER_ADMIN_REQUIRED'; end if;
    if (select count(*) from public.profiles where id=any(targets) and role in ('admin','user') and is_active)
        <>cardinality(targets) then raise exception 'STALE_PERMISSION'; end if;
    for item in select value from jsonb_array_elements(p_rows) order by value->>'uid' loop
      uid:=(item->>'uid')::uuid;
      if jsonb_typeof(item->'after') is distinct from 'object' or jsonb_typeof(item->'before') is distinct from 'object'
         then raise exception 'INVALID_PERMISSION_CODE'; end if;
      if item ? 'revertId' then
        select to_jsonb(h) into undo from jsonb_array_elements(public.admin_workspace_directory45(p_actor)->'history') h
        where h->>'id'=item->>'revertId' and h->>'uid'=uid::text and h->>'latest'='true';
        if undo is null or item->'before' is distinct from undo->'after' or item->'after' is distinct from undo->'before'
          then raise exception 'STALE_PERMISSION'; end if;
      end if;
      for k in select jsonb_object_keys(item->'after') loop
        if not (k=any(allowed)) or item->'after'->k is not distinct from item->'before'->k
          then raise exception 'INVALID_PERMISSION_CODE'; end if;
        changes:=changes+1;
      end loop;
      perform public.admin_save_workspace_access(p_actor,uid,item->'before',item->'after');
      n:=n+1;
    end loop;
    return jsonb_build_object('users',n,'changes',changes);
end;
$$;
revoke all on function public.admin_commit_menu_edits(uuid,jsonb) from public,anon,authenticated;
grant execute on function public.admin_commit_menu_edits(uuid,jsonb) to service_role;
