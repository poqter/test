-- 1.3 is an explicit per-account grant, including for administrators.
-- Installation and one-time activation are separate. Never seed future accounts here.
insert into public.hwarang_permissions
(permission_code, app_code, group_label, display_name, description, sort_order, default_granted)
values ('workspace.contract_image_excel', 'workspace', '상담', '이미지 → 엑셀', '계약정보 화면 읽기 및 엑셀 저장', 25, false)
on conflict (permission_code) do nothing;

create or replace function public.get_hwarang_effective_permissions(p_user_id uuid)
returns table(permission_code text)
language sql
stable
security definer
set search_path = ''
as $$
    select perm.permission_code
    from public.hwarang_permissions perm
    join public.profiles p on p.id = p_user_id and p.is_active = true
    left join public.hwarang_user_permissions up
      on up.user_id = p_user_id
     and up.permission_code = perm.permission_code
    where perm.is_active = true
      and (perm.permission_code <> 'workspace.contract_image_excel' or up.is_allowed is true)
      and (
          p.role = 'super_admin'
          or coalesce(up.is_allowed, perm.default_granted) = true
      )
    order by perm.sort_order, perm.permission_code;
$$;

revoke all on function public.get_hwarang_effective_permissions(uuid)
from public, anon, authenticated;
grant execute on function public.get_hwarang_effective_permissions(uuid)
to service_role;

-- Fixed, hash-pinned program text from the approved 1.3 build only. No input records.
-- A public checkout cannot run the reader on its own.
create table if not exists private.workspace_contract_reader (
    version text primary key check (version = '1.3'),
    source text not null check (octet_length(source) = 27258)
);
alter table private.workspace_contract_reader enable row level security;
revoke all on private.workspace_contract_reader from public, anon, authenticated, service_role;
grant select on private.workspace_contract_reader to service_role;

-- Called without a permission cache on entry and at the start of every new import.
create or replace function public.workspace_contract_image_gate(p_user_id uuid, p_open boolean)
returns jsonb language sql stable security invoker set search_path = '' as $$
    select coalesce((
        select jsonb_build_object('allowed', true, 'reader', case when p_open then r.source end)
        from private.workspace_contract_reader r
        join public.hwarang_app_access a on a.user_id = p_user_id and a.app_code = 'workspace' and a.is_enabled
        where r.version = '1.3'
          and exists (select 1 from public.get_hwarang_effective_permissions(p_user_id) e
                      where e.permission_code = 'workspace.contract_image_excel')
    ), jsonb_build_object('allowed', false));
$$;
revoke all on function public.workspace_contract_image_gate(uuid,boolean) from public, anon, authenticated;
grant execute on function public.workspace_contract_image_gate(uuid,boolean) to service_role;

-- A separate, atomic toggle avoids rewriting other permissions, app access or reporting lines.
create or replace function public.admin_set_contract_image_excel(
    p_actor uuid, p_target uuid, p_expected boolean, p_enabled boolean
) returns boolean language plpgsql security invoker set search_path = '' as $$
declare
    code constant text := 'workspace.contract_image_excel';
    previous boolean;
begin
    perform 1 from public.profiles where id = p_actor and is_active and role = 'super_admin' for share;
    if not found then raise exception 'SUPER_ADMIN_REQUIRED'; end if;
    if p_enabled is null or p_expected is null then raise exception 'INVALID_PERMISSION_CODE'; end if;
    perform 1 from public.profiles p
        join public.hwarang_app_access a on a.user_id=p.id and a.app_code='workspace' and a.is_enabled
        join public.hwarang_permissions c on c.permission_code=code and c.is_active
        where p.id=p_target and p.is_active for update of p;
    if not found then raise exception 'WORKSPACE_ACCESS_REQUIRED'; end if;
    select is_allowed into previous from public.hwarang_user_permissions
        where user_id=p_target and permission_code=code for update;
    previous := coalesce(previous, false);
    if previous = p_enabled then return previous; end if;
    if previous <> p_expected then raise exception 'STALE_PERMISSION'; end if;
    insert into public.hwarang_user_permissions(user_id,permission_code,is_allowed,updated_by)
        values(p_target,code,p_enabled,p_actor)
        on conflict (user_id,permission_code) do update
            set is_allowed=excluded.is_allowed, updated_by=p_actor, updated_at=now();
    insert into public.hwarang_admin_audit_log(actor_user_id,target_user_id,action,details)
        values(p_actor,p_target,'account_permissions_updated',
               jsonb_build_object('permissions',jsonb_build_object(code,p_enabled),'previous',previous));
    return p_enabled;
end; $$;
revoke all on function public.admin_set_contract_image_excel(uuid,uuid,boolean,boolean) from public, anon, authenticated;
grant execute on function public.admin_set_contract_image_excel(uuid,uuid,boolean,boolean) to service_role;
