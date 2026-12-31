-- Independent permission for the certificate delivery package.
-- Existing profile access starts with its effective analyzer access, without
-- changing any existing permission. Future accounts use the standard default.
do $$
begin
  if not exists (
    select 1 from public.hwarang_permissions
    where permission_code = 'workspace.menu_certificate_package'
  ) then
    insert into public.hwarang_permissions
      (permission_code, app_code, group_label, display_name, description,
       sort_order, default_granted, is_active)
    values ('workspace.menu_certificate_package', 'workspace', '업무 메뉴',
            '증권 전달 속지 패키지 제작', '메뉴 이용 권한', 136, true, true);

    insert into public.hwarang_user_permissions (user_id, permission_code, is_allowed)
    select p.id, 'workspace.menu_certificate_package',
      exists (
        select 1 from public.get_hwarang_effective_permissions(p.id) ep
        where ep.permission_code = 'workspace.menu_analyzer'
      )
    from public.profiles p
    on conflict (user_id, permission_code) do nothing;
  end if;
end $$;

create or replace function public.workspace_editable_keys45()
returns text[]
language sql
immutable
set search_path to ''
as $function$
  select array[
    'academy.assessment',
    'app.calculator',
    'workspace.briefing',
    'workspace.consultation',
    'workspace.contract_image_excel',
    'workspace.menu_analyzer',
    'workspace.menu_certificate_package',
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
$function$;
