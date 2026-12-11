-- A published pointer is assigned only after the existing publication checks.
-- Run retention in the same transaction. Audit and request-budget rows survive.
create function private.retire_briefing_editions(p_keep uuid) returns void
language plpgsql security definer set search_path='' as $$
declare
 k public.hwarang_briefings;
 revisions uuid[];
 snapshots uuid[];
 cutoff date;
begin
 select b.* into strict k from public.hwarang_briefings b
 join public.hwarang_briefing_revisions r on r.id=b.current_published_revision_id
 join public.hwarang_briefing_snapshots s on s.revision_id=r.id
 where b.id=p_keep and r.publication_status='published'
 and r.validation_status='ok' and r.coverage_status='healthy'
 and s.qa_payload->>'internal_body_ready'='true';
 perform pg_advisory_xact_lock(137227,hashtext(k.profile_code));
 if exists(select 1 from public.hwarang_briefings b where b.profile_code=k.profile_code
  and b.briefing_date>k.briefing_date and b.current_published_revision_id is not null) then
  raise exception 'A newer edition is already published';
 end if;
 select array_agg(r.id) into revisions from public.hwarang_briefing_revisions r
 join public.hwarang_briefings b on b.id=r.briefing_id
 where b.profile_code=k.profile_code and
 (b.briefing_date<k.briefing_date and exists(select 1 from public.hwarang_briefing_revisions prior where prior.briefing_id=b.id and prior.published_at is not null) or (b.id=k.id and r.revision_no<
 (select revision_no from public.hwarang_briefing_revisions where id=k.current_published_revision_id)))
 and (r.publication_status<>'hidden' or exists(select 1 from public.hwarang_briefing_snapshots s where s.revision_id=r.id and s.content_payload<>'{}'::jsonb));
 select array_agg(id) into snapshots from public.hwarang_briefing_snapshots where revision_id=any(revisions);
 update public.hwarang_briefings set current_published_revision_id=null
 where profile_code=k.profile_code and briefing_date<k.briefing_date and current_published_revision_id is not null;
 update public.hwarang_briefing_revisions set publication_status='hidden',external_share_allowed=false
 where id=any(revisions);
 -- Expire any composite containing retired text as a whole. The regular share
 -- lifecycle collects its stored assets; other tokens and shared assets survive.
 update public.hwarang_briefing_public_shares s set revoked_at=coalesce(revoked_at,now()),expires_at=least(expires_at,now())
 where (s.revision_id=any(revisions) or exists(select 1 from public.hwarang_briefing_share_components c
 where c.token=s.token and c.revision_id=any(revisions))) and (revoked_at is null or expires_at>now());
 perform set_config('hwarang.retiring_editions','on',true);
 delete from public.hwarang_briefing_actions where snapshot_id=any(snapshots);
 delete from public.hwarang_briefing_issue_sources l using public.hwarang_briefing_issues i
 where i.id=l.issue_id and i.snapshot_id=any(snapshots);
 delete from public.hwarang_briefing_issues where snapshot_id=any(snapshots);
 -- Preserve shared evidence used by the event timeline or a surviving issue.
 delete from public.hwarang_briefing_sources s where s.snapshot_id=any(snapshots)
 and not exists(select 1 from public.hwarang_briefing_issue_sources l where l.source_id=s.id)
 and not exists(select 1 from public.hwarang_briefing_event_update_sources l where l.source_id=s.id);
 update public.hwarang_briefing_snapshots set content_payload='{}',external_content_payload='{}',
 fast_brief_payload='{}',today_action_payload='{}',qa_payload='{}' where id=any(snapshots);
 perform set_config('hwarang.retiring_editions','off',true);
 update public.hwarang_briefing_daily_runs set checkpoint='{}' where group_code=k.profile_code
 and briefing_date<k.briefing_date and status='completed' and checkpoint<>'{}';
 -- Shared collection checkpoints can serve all three groups. Use the oldest
 -- current edition, and defer cleanup if a group has yet to publish.
 select case when count(distinct profile_code)=3 then min(briefing_date) end into cutoff
 from public.hwarang_briefings where current_published_revision_id is not null and profile_code in ('MARKET','NEWS','INSURANCE');
 update public.hwarang_briefing_daily_runs set checkpoint='{}'
 where group_code in ('DAILY','COLLECT') and briefing_date<cutoff and status='completed' and checkpoint<>'{}';
end $$;
revoke all on function private.retire_briefing_editions(uuid) from public,anon,authenticated,service_role;

-- Only the private, owner-executed retirement path can erase edition content.
-- A client setting the session flag cannot acquire the function owner's identity.
create or replace function private.reject_briefing_immutable_mutation() returns trigger
language plpgsql set search_path='' as $$
begin
 if current_setting('hwarang.retiring_editions',true)='on' and current_user=
 (select pg_get_userbyid(proowner) from pg_proc where oid='private.retire_briefing_editions(uuid)'::regprocedure) then
  if tg_op='DELETE' and tg_table_name in ('hwarang_briefing_actions','hwarang_briefing_issue_sources','hwarang_briefing_issues','hwarang_briefing_sources') then return old; end if;
  if tg_op='UPDATE' and tg_table_name='hwarang_briefing_snapshots' then return new; end if;
 end if;
 raise exception 'BRIEFING_IMMUTABLE_RECORD';
end $$;
create function private.on_briefing_published() returns trigger
language plpgsql security definer set search_path='' as $$
begin
 perform private.retire_briefing_editions(new.id);
 return new;
end $$;
revoke all on function private.on_briefing_published() from public,anon,authenticated,service_role;
create trigger retire_superseded_briefing after update of current_published_revision_id on public.hwarang_briefings
 for each row when (new.current_published_revision_id is not null and new.current_published_revision_id is distinct from old.current_published_revision_id)
 execute function private.on_briefing_published();
-- Apply the same rule to the existing published catalog.
do $$ declare item record; begin
 for item in select distinct on (b.profile_code) b.id from public.hwarang_briefings b
 join public.hwarang_briefing_revisions r on r.id=b.current_published_revision_id
 where r.publication_status='published' order by b.profile_code,b.briefing_date desc,r.published_at desc
 loop perform private.retire_briefing_editions(item.id); end loop;
end $$;
