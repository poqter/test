-- The UNIQUE constraint already covers this exact Academy lookup.
do $$
begin
 if to_regclass('public.academy_sessions_case_idx') is not null then
  if not exists (
   select 1 from pg_catalog.pg_index old_idx join pg_catalog.pg_index keeper
    on keeper.indrelid=old_idx.indrelid and keeper.indkey=old_idx.indkey
    and keeper.indclass=old_idx.indclass and keeper.indcollation=old_idx.indcollation
    and keeper.indoption=old_idx.indoption and keeper.indnatts=old_idx.indnatts
   join pg_catalog.pg_constraint c on c.conindid=keeper.indexrelid and c.contype='u'
   where old_idx.indexrelid='public.academy_sessions_case_idx'::regclass
   and not old_idx.indisunique and keeper.indisvalid and keeper.indisready
   and keeper.indpred is null and old_idx.indpred is null
   and keeper.indexprs is null and old_idx.indexprs is null
  ) then raise exception 'Equivalent Academy unique index missing'; end if;
  drop index public.academy_sessions_case_idx;
 end if;
end $$;

-- Only trim duplicate diagnostic payloads after success; failed jobs use
-- response samples for recovery. Keep response identifiers, usage and flags.
create function private.compact_completed_briefing_diagnostics()
returns trigger language plpgsql set search_path='' as $$
declare
 diagnostic jsonb := new.metadata->'partial_diagnostics';
 section text;
 trimmed jsonb;
begin
 diagnostic := diagnostic #- '{build,code_sha256}';
 foreach section in array array['analysis_requests','discovery_requests'] loop
  if jsonb_typeof(diagnostic->section)='array' then
   select coalesce(jsonb_agg(case when jsonb_typeof(item)='object' then
    item - 'output_text_sample' - 'source_candidates' else item end order by position),'[]'::jsonb)
   into trimmed from jsonb_array_elements(diagnostic->section) with ordinality as entries(item,position);
   diagnostic := jsonb_set(diagnostic,array[section],trimmed);
  end if;
 end loop;
 new.metadata := jsonb_set(new.metadata,'{partial_diagnostics}',diagnostic);
 return new;
end $$;
revoke all on function private.compact_completed_briefing_diagnostics() from public,anon,authenticated;
create trigger compact_completed_briefing_diagnostics before insert or update of job_status,metadata
on public.hwarang_briefing_jobs for each row
when (new.job_status='completed' and jsonb_typeof(new.metadata->'partial_diagnostics')='object')
execute function private.compact_completed_briefing_diagnostics();

update public.hwarang_briefing_jobs set metadata=metadata
where job_status='completed' and (metadata#>'{partial_diagnostics,build,code_sha256}' is not null
 or jsonb_path_exists(metadata,'$.partial_diagnostics.analysis_requests[*].output_text_sample')
 or jsonb_path_exists(metadata,'$.partial_diagnostics.discovery_requests[*].source_candidates'));
