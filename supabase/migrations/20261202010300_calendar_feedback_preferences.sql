begin;
create table private.calendar_feedback_preferences (
    owner_id uuid primary key references public.profiles(id),
    enabled boolean not null
);
create table private.calendar_feedback_preference_audit (
    id bigint generated always as identity primary key,
    owner_id uuid not null, actor uuid not null,
    previous_value boolean not null, new_value boolean not null,
    changed_at timestamptz not null default clock_timestamp()
);
create function public.calendar_feedback_preference(p_owner uuid,p_enabled boolean default null)
returns boolean language plpgsql security definer set search_path='' as $$
declare
    previous boolean;
begin
    if auth.uid() is null or not exists (
        select 1 from public.profiles actor where actor.id=auth.uid() and actor.is_active
          and (actor.id=p_owner or actor.role='super_admin')
    ) then raise exception 'Permission denied'; end if;
    if p_enabled is not null then
        perform pg_advisory_xact_lock(hashtextextended(p_owner::text, 1));
    end if;
    select enabled into previous from private.calendar_feedback_preferences where owner_id=p_owner;
    previous := coalesce(previous,true);
    if p_enabled is null or p_enabled=previous then return previous; end if;
    insert into private.calendar_feedback_preferences values(p_owner,p_enabled)
    on conflict(owner_id) do update set enabled=excluded.enabled;
    insert into private.calendar_feedback_preference_audit(owner_id,actor,previous_value,new_value)
    values(p_owner,auth.uid(),previous,p_enabled);
    return p_enabled;
end;
$$;
revoke all on function public.calendar_feedback_preference(uuid,boolean) from public,anon;
grant execute on function public.calendar_feedback_preference(uuid,boolean) to authenticated;
commit;
