-- Additive server-only endpoints. Existing clients keep their original contracts.
create function public.workspace_checked_context(p_user_id uuid)
returns jsonb language sql stable security invoker set search_path = '' as $$
  select to_jsonb(ctx) || jsonb_build_object('credentials_changed_at', sec.credentials_changed_at)
  from public.get_hwarang_workspace_context(p_user_id) ctx
  left join public.hwarang_account_security sec on sec.user_id=ctx.user_id
  where ctx.user_id=p_user_id;
$$;
revoke all on function public.workspace_checked_context(uuid) from public, anon, authenticated;
grant execute on function public.workspace_checked_context(uuid) to service_role;

-- A call observes one committed publication. Never return drafts or diagnostic payloads.
create function public.workspace_briefing_read(p_view text, p_day date default null)
returns jsonb language sql stable security invoker set search_path = '' as $$
  with ranked as (
    select b.id, b.profile_code, b.briefing_date, b.current_published_revision_id rid,
           row_number() over (partition by b.profile_code order by b.briefing_date desc,b.created_at desc,b.id) as seq
    from public.hwarang_briefings b
    where b.profile_code in ('MARKET','NEWS','INSURANCE')
      and (p_view='dates' or b.current_published_revision_id is not null)
      and (p_view in ('home','staff','dates') or (p_view='share' and b.briefing_date=p_day))
  ), editions as (
    select b.*,r.revision_no,r.revision_type,r.generated_at,r.publication_status,
           r.validation_status,r.coverage_status,r.external_share_allowed,r.external_qa_passed
    from ranked b join public.hwarang_briefing_revisions r on (r.id,r.briefing_id)=(b.rid,b.id)
    where r.publication_status='published' and b.seq <= case when p_view='dates' then 30 else 1 end
  )
  select coalesce(jsonb_agg(
    case when p_view='home' then jsonb_build_object('profile_code',e.profile_code,'briefing_date',e.briefing_date)
    else jsonb_build_object(
      'briefing',jsonb_build_object('id',e.id,'profile_code',e.profile_code,'briefing_date',e.briefing_date),
      'revision',jsonb_build_object('id',e.rid,'briefing_id',e.id,'revision_no',e.revision_no,
        'revision_type',e.revision_type,'generated_at',e.generated_at,'publication_status',e.publication_status,
        'validation_status',e.validation_status,'coverage_status',e.coverage_status,
        'external_share_allowed',e.external_share_allowed,'external_qa_passed',e.external_qa_passed),
      'snapshot', jsonb_build_object('id',s.id,'revision_id',s.revision_id,
        'qa_payload',jsonb_build_object('public_body_ready',s.qa_payload->'public_body_ready',
                                       'internal_body_ready',s.qa_payload->'internal_body_ready'))
        || case when p_view='dates' then '{}'::jsonb else jsonb_build_object(
          'content_payload',s.content_payload,
          'external_content_payload',case
            when p_view='share' then '{}'::jsonb
            when jsonb_typeof(s.content_payload->'issues')='array' and s.content_payload->'issues'<>'[]'::jsonb then '{}'::jsonb
            else s.external_content_payload end) end,
      'actions',case when p_view='staff' then (
        select coalesce(jsonb_agg(jsonb_build_object('id',a.id,'title',a.title,
          'audience_segments',a.audience_segments,'communication_state',a.communication_state,
          'conversation_payload',a.conversation_payload,'workspace_actions',a.workspace_actions)
          order by a.sort_order,a.id),'[]'::jsonb)
        from public.hwarang_briefing_actions a where a.snapshot_id=s.id
      ) else '[]'::jsonb end)
    end order by e.profile_code,e.seq
  ),'[]'::jsonb) from editions e join public.hwarang_briefing_snapshots s on s.revision_id=e.rid;
$$;
revoke all on function public.workspace_briefing_read(text,date) from public, anon, authenticated;
grant execute on function public.workspace_briefing_read(text,date) to service_role;

-- Per-edition chunks, transactional and replay safe. Unchanged timelines remain append-only.
create function public.workspace_briefing_events(p_items jsonb)
returns jsonb language plpgsql security invoker set search_path = '' as $$
declare item jsonb; ev jsonb; change_row jsonb; eid uuid; result jsonb := '{}'::jsonb;
begin
  if p_items is null or jsonb_typeof(p_items)<>'array' or jsonb_array_length(p_items) not between 1 and 50 then
    raise exception 'Invalid briefing batch' using errcode='22023';
  end if;
  for item in select value from jsonb_array_elements(p_items) with ordinality t(value,ord)
               order by value->'event'->>'event_key', ord loop
    ev:=item->'event'; change_row:=item->'update';
    insert into public.hwarang_briefing_events as current_event
      (event_key,canonical_title,primary_category,event_status,first_seen_at,last_seen_at,metadata)
    values (ev->>'event_key',ev->>'canonical_title',ev->>'primary_category',ev->>'event_status',
            (ev->>'first_seen_at')::timestamptz,(ev->>'last_seen_at')::timestamptz,ev->'metadata')
    on conflict(event_key) do update set
      canonical_title=coalesce(nullif(excluded.canonical_title,''),current_event.canonical_title),
      primary_category=coalesce(nullif(excluded.primary_category,''),current_event.primary_category),
      event_status=excluded.event_status,
      last_seen_at=greatest(current_event.last_seen_at,excluded.last_seen_at),
      metadata=case when excluded.metadata='{}'::jsonb then current_event.metadata else excluded.metadata end
    returning id into eid;
    insert into public.hwarang_briefing_event_updates
      (event_id,revision_id,update_key,update_type,evidence_status,title,change_summary,observed_at,details)
    values (eid,(change_row->>'revision_id')::uuid,change_row->>'update_key',change_row->>'update_type',
            change_row->>'evidence_status',change_row->>'title',change_row->>'change_summary',
            (change_row->>'observed_at')::timestamptz,change_row->'details')
    on conflict(event_id,update_key) do nothing;
    result:=result || jsonb_build_object(ev->>'event_key',eid);
  end loop;
  return result;
end $$;
revoke all on function public.workspace_briefing_events(jsonb) from public, anon, authenticated;
grant execute on function public.workspace_briefing_events(jsonb) to service_role;
notify pgrst, 'reload schema';
