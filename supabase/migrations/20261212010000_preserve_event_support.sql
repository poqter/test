-- Historical event requests remain readable under the existing row policies.
-- Older edit RPCs turn an omitted help field into NULL.
create function private.sales_preserve_event_support() returns trigger
language plpgsql set search_path='' as $$
begin
  if tg_op = 'INSERT' then
    if nullif(new.help,'') is not null or new.help_recipient is not null then
      raise exception '일정 지원 요청 신규 작성이 종료되었습니다.' using errcode='23514';
    end if;
  else
    if (nullif(new.help,'') is not null and new.help is distinct from old.help)
       or (new.help_recipient is not null and new.help_recipient is distinct from old.help_recipient) then
      raise exception '기존 지원 요청의 내용과 대상은 변경할 수 없습니다.' using errcode='23514';
    end if;
    new.help := old.help;
    new.help_recipient := old.help_recipient;
  end if;
  return new;
end $$;
revoke all on function private.sales_preserve_event_support() from public, anon, authenticated;
drop trigger sales_support_event on public.sales_events;
create trigger sales_support_event before insert or update of help, help_recipient
on public.sales_events for each row execute function private.sales_preserve_event_support();
