-- Keep initial free-operation verification, positive budgets and the explicit
-- disable switch. A populated verification date is review metadata, not a timer
-- that stops sends. No table values, schedules, or grants are changed.
do $patch$
declare
 item record;
 body text;
begin
 for item in select * from (values
  ('private.kakao_function_enter(uuid,text)', ' or c.cost_verified_until<=clock_timestamp()', ''),
  ('private.kakao_service_claim(uuid,uuid)', ' or ctl.cost_verified_until<=clock_timestamp()', ''),
  ('private.kakao_service_gate()', 'coalesce(c.cost_verified_until>now(),false)', '(c.cost_verified_until is not null)'),
  ('private.kakao_service_reserve(uuid,date,bigint,text[],text)', ' or ctl.cost_verified_until<=clock_timestamp()', '')
 ) as changes(signature,old_expression,new_expression)
 loop
  body:=pg_get_functiondef(item.signature::regprocedure);
  if length(body)-length(replace(body,item.old_expression,''))<>length(item.old_expression) then
   raise exception 'Cost verification date guard drift: %',item.signature;
  end if;
  execute replace(body,item.old_expression,item.new_expression);
 end loop;
end
$patch$;
