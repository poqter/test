-- Calendar RPC keeps its existing invoker and grants. Reuse a stamp only for a full, matching range.
create or replace function public.sales_calendar_changes(first_day date,last_day date,p_member uuid default null,p_team boolean default false,p_known jsonb default null)
returns jsonb language plpgsql stable security invoker set search_path='' as $$
declare me record; target_unit uuid; versions jsonb; lo date; hi date; result jsonb;
begin
 if auth.uid() is null or first_day is null or last_day is null or last_day-first_day not between 0 and 62 then
  raise exception 'Invalid calendar request' using errcode='22023';end if;
 select * into me from private.sales_scope() where member=auth.uid();
 if me.member is null then raise exception 'Calendar access denied' using errcode='42501';end if;
 target_unit:=me.unit;
 if p_member is not null then
  if not me.managed then raise exception 'Calendar access denied' using errcode='42501';end if;
  select unit into target_unit from private.sales_scope() where member=p_member;
  if target_unit is null then raise exception 'Calendar access denied' using errcode='42501';end if;
 end if;
 versions:=private.sales_calendar_day_stamps(first_day,last_day,target_unit);
 if versions is null then raise exception 'Calendar access denied' using errcode='42501';end if;
 select min(key::date),max(key::date) into lo,hi from jsonb_each_text(versions)
 where value is distinct from p_known->>key;
 if lo is null then result:=jsonb_build_object('unchanged',true);
 else result:=public.sales_calendar_payload(lo,hi,p_member,p_team);end if;
 return result||jsonb_build_object('versions',versions,'replaceFirst',lo,'replaceLast',hi,
  'unit',target_unit,'stamp',case when lo=first_day and hi=last_day and result->>'unit'=target_unit::text
                 and result->>'stamp' is not null then result->>'stamp'
            else private.sales_calendar_stamp(first_day,last_day,target_unit) end);
end $$;

-- Evaluate only the request-constant auth.uid() once per statement.
-- Keep the exact existing owner, team, role, write checks and policy modes.
do $policy$
declare pol record; clause text; previous_path text := current_setting('search_path');
begin
  perform set_config('search_path','pg_catalog',true);
  perform set_config('lock_timeout','3s',true);
  for pol in select p.* from pg_catalog.pg_policies p join (values
      ('sales_activity_signals','activity_signal_read'),
      ('sales_calendar_signals','sales_calendar_signals_read'),
      ('sales_contracts','contracts_add'),
      ('sales_contracts','contracts_change'),
      ('sales_empty_days','empty_add'),
      ('sales_empty_days','empty_remove'),
      ('sales_events','event_edit'),
      ('sales_events','event_insert'),
      ('sales_followups','follow_add'),
      ('sales_followups','follow_edit'),
      ('sales_notices','sales_notices_read'),
      ('sales_notices','sales_notices_seen'),
      ('sales_report_drafts','report_draft_owner'),
      ('sales_reports','report_edit'),
      ('sales_reports','report_insert'),
      ('sales_reports','report_read'),
      ('sales_reviews','review_author_update'),
      ('sales_reviews','review_insert')
    ) as keep(tbl,polname) on p.tablename=keep.tbl and p.policyname=keep.polname
    where p.schemaname='public' order by p.tablename,p.policyname
  loop
    if (coalesce(pol.qual,'')||coalesce(pol.with_check,'')) not like '%auth.uid()%' then continue; end if;
    if (coalesce(pol.qual,'')||coalesce(pol.with_check,'')) ilike '%select auth.uid()%' then continue; end if;
    clause := format('alter policy %I on %I.%I',pol.policyname,pol.schemaname,pol.tablename);
    if pol.qual is not null then
      clause := clause || ' using (' || replace(pol.qual,'auth.uid()','(select auth.uid())') || ')';
    end if;
    if pol.with_check is not null then
      clause := clause || ' with check (' || replace(pol.with_check,'auth.uid()','(select auth.uid())') || ')';
    end if;
    execute clause;
  end loop;
  perform set_config('search_path',previous_path,true);
end $policy$;
