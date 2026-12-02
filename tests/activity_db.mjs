import {PGlite} from './studio_db/node_modules/@electric-sql/pglite/dist/index.js';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const db=new PGlite();
await db.exec(`create role anon;create role authenticated;
create schema auth;create schema private;
create function auth.uid() returns uuid language sql as $$select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid$$;
grant usage on schema auth to authenticated;
create table public.sales_events(id uuid primary key,owner uuid not null default auth.uid(),unit uuid not null,day date not null,start_time time,end_time time,kind text not null,title text not null,place text default '',note text default '',common boolean default false,status text default '예정',result text default '',help text default '',revision integer default 1,companion uuid,time_pending boolean default false);
create function private.version() returns trigger language plpgsql as $$begin new.revision=old.revision+1;return new;end$$;
create trigger version before update on public.sales_events for each row execute function private.version();
alter table public.sales_events enable row level security;
create policy own on public.sales_events to authenticated using(owner=auth.uid()) with check(owner=auth.uid());
grant select,insert,update on public.sales_events to authenticated;`);
await db.exec(fs.readFileSync(new URL('../supabase/migrations/35_Sales_Linked_Activities.sql',import.meta.url),'utf8'));
const migration=fs.readFileSync(new URL('../supabase/migrations/20261106044148_sales_followup_context.sql',import.meta.url),'utf8');
await db.exec(migration);await db.exec(migration);
const owner='11111111-1111-4111-8111-111111111111',other='22222222-2222-4222-8222-222222222222',event='33333333-3333-4333-8333-333333333333',follow='44444444-4444-4444-8444-444444444444';
await db.query(`insert into public.sales_events(id,owner,unit,day,kind,title,time_pending,companion,contact_method) values($1,$2,$2,'2026-11-06','TA','연락',true,$3,'전화')`,[event,owner,other]);
const data={day:'2026-11-06',start_time:null,end_time:null,kind:'TA',title:'연락',place:'지점',note:'메모',help:'',common:false,status:'연기',result:'재예약',companion:other,time_pending:true};
async function call(rev,next=follow,day='2026-11-07'){return (await db.query('select public.sales_edit_event($1,$2,$3::jsonb,$4::date,$5) as ok',[event,rev,JSON.stringify(data),day,next])).rows[0].ok;}
await db.exec(`set role authenticated;set request.jwt.claim.sub='${other}'`);
assert.equal(await call(1),false,'another user cannot update');
await db.exec(`set request.jwt.claim.sub='${owner}'`);
await assert.rejects(()=>call(1,follow,'2026-11-05'));
assert.equal((await db.query('select revision from public.sales_events where id=$1',[event])).rows[0].revision,1,'invalid followup is atomic');
assert.equal(await call(1),true);
const saved=(await db.query('select * from public.sales_events where id=$1',[follow])).rows[0];
assert.equal(saved.time_pending,true);assert.equal(saved.companion,other);assert.equal(saved.previous_event,event);assert.equal(saved.case_id,event);assert.equal(saved.contact_method,'전화');assert.equal(saved.status,'예정');assert.equal(saved.result,'');
assert.equal(await call(1),false,'stale revision is rejected');
assert.equal((await db.query('select count(*)::int as n from public.sales_events')).rows[0].n,2);
await db.exec('reset role');
assert.equal((await db.query("select prosecdef from pg_proc where oid='public.sales_edit_event(uuid,integer,jsonb,date,uuid)'::regprocedure")).rows[0].prosecdef,false);
console.log('PASS: followup context, case link, RLS isolation, stale revision, atomic rollback, repeat-safe migration');
// Minimal live authorization fixtures for the additive calendar migration.
await db.exec(`
create table public.profiles(id uuid primary key,organization_unit_id uuid,display_name text,is_active boolean default true);
create table public.sales_reports(id uuid,owner uuid,day date,submitted boolean);
create function private.sales_enabled() returns boolean language sql as $$select auth.uid() is not null$$;
create function private.sales_scope() returns table(member uuid,label text,unit uuid,managed boolean) language sql security definer as $$select id,display_name,organization_unit_id,true from public.profiles where id=auth.uid()$$;
create function private.sales_branch_members() returns table(member uuid,label text) language sql security definer as $$select p.id,p.display_name from public.profiles p join public.profiles me on me.organization_unit_id=p.organization_unit_id where me.id=auth.uid()$$;
create function private.sales_scope_for(uuid,boolean) returns table(member uuid,label text,unit uuid,managed boolean) language sql as $$select * from private.sales_scope()$$;
create function private.sales_admin() returns boolean language sql as $$select true$$;
grant usage on schema private to authenticated;
insert into public.profiles values('${owner}','${owner}','owner',true),('${other}','${owner}','other',true);
`);
await db.exec(fs.readFileSync(new URL('../supabase/migrations/20261106074531_sales_smooth_sync_archive.sql',import.meta.url),'utf8'));
await db.exec(`set role authenticated;set request.jwt.claim.sub='${owner}'`);
const stamp=async()=> (await db.query("select public.sales_calendar_stamp('2026-11-01','2026-11-30',$1) as v",[owner])).rows[0].v;
const initial=await stamp();assert.equal(await stamp(),initial);
const series='55555555-5555-4555-8555-555555555555';
await db.query("insert into public.sales_events(id,unit,day,kind,title,series_id) values($1,$2,'2026-11-14','AP','repeat 1',$3),($4,$2,'2026-11-21','AP','repeat 2',$3)",['66666666-6666-4666-8666-666666666666',owner,series,'77777777-7777-4777-8777-777777777777']);
assert.notEqual(await stamp(),initial,'creation changes stamp');
const archive=async(id,rev,future=false,restore=false)=>(await db.query('select public.sales_archive_event($1,$2,$3,$4) as n',[id,rev,future,restore])).rows[0].n;
await db.exec(`set request.jwt.claim.sub='${other}'`);
await assert.rejects(()=>archive(event,2),'another owner cannot archive');
assert.equal((await db.query("select public.sales_calendar_stamp('2026-11-01','2026-11-30',$1) as v",[other])).rows[0].v,null,'unrelated unit stamp is private');
await db.exec(`set request.jwt.claim.sub='${owner}'`);
await assert.rejects(()=>archive(event,1),'stale revision blocked');
const before=await stamp();
assert.equal(await archive('66666666-6666-4666-8666-666666666666',1,true),2);
assert.notEqual(await stamp(),before,'deletion changes stamp');
assert.equal((await db.query("select count(*)::int as n from private.sales_calendar_days('2026-11-01','2026-11-30')")).rows[0].n,2,'deleted events excluded from branch summaries');
assert.equal(await archive('66666666-6666-4666-8666-666666666666',1,true),0,'lost response retry safe');
await assert.rejects(()=>db.query("update public.sales_events set title='wrong' where id=$1",['66666666-6666-4666-8666-666666666666']),'deleted events cannot be edited');
assert.equal(await archive('66666666-6666-4666-8666-666666666666',2,false,true),1);
assert.equal((await db.query('select previous_event from public.sales_events where id=$1',[follow])).rows[0].previous_event,event,'linked history untouched');
// Many independent registrations, no overwrites; duplicate request remains one row.
await db.exec(`insert into public.sales_events(id,unit,day,kind,title) select md5('load-'||i)::uuid,'${owner}','2026-11-10','AP','load-'||i from generate_series(1,1000) i on conflict(id) do nothing`);
await db.exec(`insert into public.sales_events(id,unit,day,kind,title) select md5('load-'||i)::uuid,'${owner}','2026-11-10','AP','load-'||i from generate_series(1,1000) i on conflict(id) do nothing`);
assert.equal((await db.query("select count(*)::int as n from public.sales_events where title like 'load-%'")).rows[0].n,1000);
console.log('PASS: owner-only archive/restore, stale revision, repeated request, period stamps, scope isolation, linked history, 1000 independent registrations');
await db.exec('reset role');
await db.exec(fs.readFileSync(new URL('../supabase/migrations/20261107203631_sales_calendar_fast_payload.sql',import.meta.url),'utf8'));
await db.exec(`set role authenticated;set request.jwt.claim.sub='${owner}'`);
const context=(await db.query('select public.sales_calendar_context() as v')).rows[0].v;
assert.equal(context.members.length,1);assert.equal(context.branch.length,2);
const payload=async(member=null)=>(await db.query("select public.sales_calendar_payload('2026-11-01','2026-11-30',$1,true) as v",[member])).rows[0].v;
const bundle=await payload();assert.equal(bundle.rows.length,1003,'JSON payload is not truncated at the REST row limit');
assert.equal(bundle.stamp,await stamp());assert.equal(bundle.unit,owner);
assert.ok(bundle.rows.every(r=>!('note' in r)&&!('place' in r)&&!('result' in r)));
await assert.rejects(()=>payload(other),'out-of-scope member denied');
await assert.rejects(()=>db.query("select public.sales_calendar_payload(null,'2026-11-30',null,false)"));
await assert.rejects(()=>db.query("select public.sales_calendar_payload('2026-01-01','2026-11-30',null,false)"));
await db.query("update public.sales_events set note='signal test' where id=$1",[event]);
const version=(await db.query('select version from public.sales_calendar_signals where unit=$1',[owner])).rows[0].version;
assert.equal(Number(version),1);
await assert.rejects(()=>db.query('insert into public.sales_calendar_signals(unit) values($1)',[owner]));
await db.exec(`set request.jwt.claim.sub='${other}'`);
const peer=await payload();assert.equal(peer.rows.length,0,'caller RLS protects peer detail');
assert.equal(peer.summary.length,1003,'authorized branch summaries remain available');
assert.ok(peer.summary.every(r=>!('title' in r)&&!('help' in r)));
await db.exec('reset role');
await db.exec(`insert into public.profiles values('88888888-8888-4888-8888-888888888888','88888888-8888-4888-8888-888888888888','outside',true);set role authenticated;set request.jwt.claim.sub='88888888-8888-4888-8888-888888888888'`);
assert.equal((await db.query('select * from public.sales_calendar_signals')).rows.length,0,'other unit cannot subscribe/read signals');
await db.exec('reset role;set role anon');
await assert.rejects(()=>db.query('select public.sales_calendar_context()'));
await assert.rejects(()=>payload());
console.log('PASS: bundled reads, >1000 rows, RLS-private details, anonymous/scope denial, signal isolation and client write denial');
await db.exec('reset role');
{
const timeMigration=fs.readFileSync(new URL('../supabase/migrations/20261109154325_sales_followup_time_selection.sql',import.meta.url),'utf8');
await db.exec(timeMigration);await db.exec(timeMigration);
await db.exec(`set role authenticated;set request.jwt.claim.sub='${owner}'`);
const before=(await db.query('select * from public.sales_events where id=$1',[event])).rows[0];
const nextId='99999999-9999-4999-8999-999999999999';
const delayed={...before,status:'연기',result:'시간 변경',follow_start_time:'16:10',follow_end_time:'17:20',follow_time_pending:false};
await db.query('select public.sales_edit_event($1,$2,$3::jsonb,$4::date,$5)',[event,before.revision,JSON.stringify(delayed),'2026-11-12',nextId]);
const after=(await db.query('select * from public.sales_events where id=$1',[event])).rows[0];
const shifted=(await db.query('select * from public.sales_events where id=$1',[nextId])).rows[0];
assert.equal(after.start_time,before.start_time);assert.equal(after.end_time,before.end_time);assert.equal(after.note,before.note);
assert.equal(shifted.start_time,'16:10:00');assert.equal(shifted.end_time,'17:20:00');assert.equal(shifted.previous_event,event);assert.equal(shifted.note,before.note);
await assert.rejects(()=>db.query('select public.sales_edit_event($1,$2,$3::jsonb,$4::date,$5)',[event,after.revision,JSON.stringify({...delayed,follow_end_time:'15:00'}),'2026-11-13','77777777-7777-4777-8777-777777777777']));
assert.equal((await db.query('select revision from public.sales_events where id=$1',[event])).rows[0].revision,after.revision,'invalid follow-up rolls back original update');
console.log('PASS: selected follow-up times, original time/note preservation, atomic invalid-time rollback');
}
// Apply the current deletion policy after exercising the historical migrations.
await db.exec('reset role');
await db.exec(`
create function private.sales_version() returns trigger language plpgsql as $$begin new.revision=old.revision+1;return new;end$$;
create table public.sales_reviews(id uuid primary key default gen_random_uuid(),event uuid references public.sales_events,reviewer uuid,message text);
`);
for(const name of ['34_Sales_Contracts.sql','36_Sales_Followups.sql','31_Sales_Activity_Notifications.sql','20261109180504_calendar_immediate_delete.sql'])
 await db.exec(fs.readFileSync(new URL('../supabase/migrations/'+name,import.meta.url),'utf8'));
await db.exec(`set role authenticated;set request.jwt.claim.sub='${owner}'`);
const erase=async(id,revision,future=false)=>(await db.query('select public.sales_delete_event($1,$2,$3) as n',[id,revision,future])).rows[0].n;
const original=(await db.query('select * from public.sales_events where id=$1',[event])).rows[0];
await db.query("insert into public.sales_contracts(id,event,day,insurer,category,payment,amount,status) values(gen_random_uuid(),$1,'2026-11-06','fixture','인보험','월납',50000,'청약 접수')",[event]);
const task=(await db.query("insert into public.sales_followups(id,source,due,title) values(gen_random_uuid(),$1,'2026-11-20','보존할 후속 활동') returning id",[event])).rows[0].id;
await db.exec('reset role');
await db.query("insert into public.sales_notices(recipient,event,message) values($1,$2,'삭제 대상 알림')",[owner,event]);
await db.query("insert into public.sales_reviews(event,reviewer,message) values($1,$2,'삭제 대상 의견')",[event,owner]);
await db.exec(`set role authenticated;set request.jwt.claim.sub='${other}'`);
await assert.rejects(()=>erase(event,original.revision),'another owner cannot delete');
await db.exec(`set request.jwt.claim.sub='${owner}'`);
await assert.rejects(()=>erase(event,original.revision-1),'stale revision cannot delete');
await assert.rejects(()=>archive(event,original.revision,false,true),'restoration is retired');
const stampBeforeDelete=await stamp();
const signalBeforeDelete=Number((await db.query('select version from public.sales_calendar_signals where unit=$1',[owner])).rows[0].version);
assert.equal(await erase(event,original.revision),1);
assert.notEqual(await stamp(),stampBeforeDelete,'physical deletion invalidates the visible-range stamp');
assert.ok(Number((await db.query('select version from public.sales_calendar_signals where unit=$1',[owner])).rows[0].version)>signalBeforeDelete,'physical deletion emits a realtime signal');
assert.equal((await db.query('select count(*)::int as n from public.sales_events where id=$1',[event])).rows[0].n,0);
const contract=(await db.query('select * from public.sales_contracts')).rows[0];
assert.equal(contract.event,null);assert.equal(Number(contract.amount),50000,'contract survives deletion');
assert.equal((await db.query('select source from public.sales_followups where id=$1',[task])).rows[0].source,null);
const preserved=(await db.query('select previous_event,case_id from public.sales_events where id=$1',[follow])).rows[0];
assert.equal(preserved.previous_event,null);assert.equal(preserved.case_id,event,'linked history retains its case identity');
assert.ok(!(await payload()).rows.some(r=>r.id===event),'deleted event removed from calendar payload');
await assert.rejects(()=>erase(event,original.revision),'repeated deletion cannot delete another event');
const scheduled=(await db.query("select public.schedule_sales_followup($1,'2026-11-20','AP') as id",[task])).rows[0].id;
assert.equal((await db.query('select unit from public.sales_events where id=$1',[scheduled])).rows[0].unit,owner,'detached task remains schedulable');
await db.exec('reset role');
assert.equal((await db.query('select count(*)::int as n from public.sales_reviews where event=$1',[event])).rows[0].n,0);
assert.equal((await db.query('select count(*)::int as n from public.sales_notices where event=$1',[event])).rows[0].n,0);
const repeatIds=['aaaaaaa1-aaaa-4aaa-8aaa-aaaaaaaaaaaa','aaaaaaa2-aaaa-4aaa-8aaa-aaaaaaaaaaaa','aaaaaaa3-aaaa-4aaa-8aaa-aaaaaaaaaaaa','aaaaaaa4-aaaa-4aaa-8aaa-aaaaaaaaaaaa'];
const repeatSeries='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
for(const [i,id] of repeatIds.entries())await db.query("insert into public.sales_events(id,owner,unit,day,kind,title,series_id) values($1,$2,$2,$3,'AP','current repeat',$4)",[id,owner,['2026-11-10','2026-11-17','2026-11-24','2026-12-01'][i],repeatSeries]);
await db.exec(`set role authenticated;set request.jwt.claim.sub='${owner}'`);
assert.equal(await erase(repeatIds[1],1),1,'single deletion retains other occurrences');
assert.equal((await db.query('select count(*)::int as n from public.sales_events where series_id=$1',[repeatSeries])).rows[0].n,3);
assert.equal(await erase(repeatIds[2],1,true),2,'future deletion preserves earlier occurrences');
assert.equal((await db.query('select id from public.sales_events where series_id=$1',[repeatSeries])).rows[0].id,repeatIds[0]);
assert.equal(await archive(repeatIds[0],1),1,'old clients also delete immediately');
await db.exec('reset role;set role anon');
await assert.rejects(()=>erase(follow,1),'anonymous caller denied');
console.log('PASS: current permanent deletion, revision/owner/anonymous guards, single/future repeat, retired restore, contract/task/case preservation, calendar payload/stamp/realtime invalidation');


// Updating a weekly series uses the same row policies and rolls back on stale membership.
await db.exec('reset role');
await db.exec(fs.readFileSync(new URL('../supabase/migrations/20261116023000_calendar_edit_recurring.sql',import.meta.url),'utf8'));
const seriesRows=['91111111-1111-4111-8111-111111111111','92222222-2222-4222-8222-222222222222','93333333-3333-4333-8333-333333333333','94444444-4444-4444-8444-444444444444'];
for(const [index,id] of seriesRows.entries()){
 await db.query("insert into public.sales_events(id,owner,unit,day,kind,title,series_id,status) values($1,$2,$2,date '2026-12-01'+$3::int,'AP','기존',$4,$5)",
   [id,owner,index*7,series,index===3?'완료':'예정']);
}
await db.exec(`set role authenticated;set request.jwt.claim.sub='${other}'`);
const changes={...data,day:'2026-12-09',status:'예정',result:'',title:'변경'};
const future={[seriesRows[2]]:{revision:1,data:{title:'변경',day:'2026-12-16',status:'완료',result:'유지 대상'}}};
const recurring=async(patch)=> (await db.query('select public.sales_edit_recurring_event($1,1,$2::jsonb,null,null,$3::jsonb) as n',
 [seriesRows[1],JSON.stringify(changes),JSON.stringify(patch)])).rows[0].n;
await assert.rejects(()=>recurring(future));
await db.exec(`set request.jwt.claim.sub='${owner}'`);
await assert.rejects(()=>recurring({}),'stale planned scope is rejected');
await assert.rejects(()=>recurring({...future,[seriesRows[3]]:{revision:1,data:{title:'불허'}}}),'extra ID rolls back edits');
assert.equal(await recurring(future),2);
const updated=(await db.query("select day::text,title,status,result from public.sales_events where id=any($1::uuid[]) order by day",[seriesRows])).rows;
assert.deepEqual(updated.map(row=>[row.day,row.title,row.status,row.result]),[
 ['2026-12-01','기존','예정',''],['2026-12-09','변경','예정',''],
 ['2026-12-16','변경','예정',''],['2026-12-22','기존','완료',''],
]);
console.log('PASS recurring edit ownership, selected cutoff, date shift, stale rollback, preserved result');

await db.close();

await import('./calendar_feedback_reply_db.mjs');
await import('./calendar_feedback_dispatch_worker.mjs');
