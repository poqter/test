// No production records, connections or credentials. Exercise both RPC contracts and role gates.
import {PGlite} from './studio_db/node_modules/@electric-sql/pglite/dist/index.js';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const db = new PGlite();
const base = fs.readFileSync('supabase/migrations/16_Briefing_Engine_V1_6_Action_Intelligence_FINAL.sql','utf8');
const uid = '11111111-1111-4111-8111-111111111111';
const rev = '22222222-2222-4222-8222-222222222222';
const stamp = '2026-12-28T04:00:00Z';
const first = '2026-12-27T04:00:00Z';
await db.exec(`
 create role anon; create role authenticated; create role service_role;
 create function public.get_hwarang_workspace_context(uuid) returns table(user_id uuid,is_active boolean)
 language sql as $$select $1,true where $1='${uid}'::uuid$$;
 create table public.hwarang_account_security(user_id uuid,credentials_changed_at timestamptz);
 insert into public.hwarang_account_security values ('${uid}','${stamp}');
 create table public.hwarang_briefings(id uuid, profile_code text, briefing_date date, current_published_revision_id uuid, created_at timestamptz);
 create table public.hwarang_briefing_revisions(id uuid primary key, briefing_id uuid,revision_no int,revision_type text,generated_at timestamptz,
 publication_status text, validation_status text,coverage_status text,external_share_allowed boolean,external_qa_passed boolean);
 create table public.hwarang_briefing_snapshots(id uuid,revision_id uuid,qa_payload jsonb,content_payload jsonb,external_content_payload jsonb);
 create table public.hwarang_briefing_actions(id uuid,snapshot_id uuid,title text,audience_segments text[],communication_state text,
 conversation_payload jsonb,workspace_actions jsonb,sort_order int);
 insert into public.hwarang_briefings values ('${uid}','NEWS','2026-12-28','${rev}',now());
 insert into public.hwarang_briefing_revisions values ('${rev}','${uid}',1,'initial',now(),'published','ok','healthy',true,true);
 insert into public.hwarang_briefing_snapshots values ('${uid}','${rev}','{"public_body_ready":true,"internal_body_ready":true,"large":"omit"}','{"title":"synthetic"}','{"schema":"hwarang-public-v2"}');
 insert into public.hwarang_briefing_actions values (gen_random_uuid(),'${uid}','test','{}','test','{}','{}',1);
`);
for (const suffix of ['events','event_updates']) {
  const start=base.indexOf('create table public.hwarang_briefing_'+suffix+' (');
  assert(start>0);
  await db.exec(base.slice(start,base.indexOf(');',start)+2));
}
await db.exec('grant select,insert,update on all tables in schema public to service_role');
await db.exec(fs.readFileSync('supabase/migrations/20261228131000_workspace_request_budget.sql','utf8'));
const scalar=async (sql,values=[]) => (await db.query('select (select '+sql+') as value',values)).rows[0].value;
for (const role of ['anon','authenticated']) {
  await db.exec('set role '+role);
  for(const call of ["workspace_checked_context(null)","workspace_briefing_read('home')","workspace_briefing_events('[]')"]) {
    await assert.rejects(()=>scalar(call),e=>e.code==='42501');
  }
  await db.exec('reset role');
}
await db.exec('set role service_role');
assert.equal((await scalar("workspace_checked_context($1)",[uid])).user_id,uid);
assert.equal(await scalar("workspace_checked_context($1)",[rev]),null);
const view=(kind,day=null)=>scalar('workspace_briefing_read($1,$2)',[kind,day]);
assert.deepEqual(await view('home'),[{profile_code:'NEWS',briefing_date:'2026-12-28'}]);
assert.equal((await view('staff'))[0].actions.length,1);
assert.equal((await view('staff'))[0].snapshot.external_content_payload.schema,'hwarang-public-v2');
await db.exec(`update public.hwarang_briefing_snapshots set content_payload='{"issues":[{"title":"article"}]}'`);
assert.deepEqual((await view('staff'))[0].snapshot.external_content_payload,{});
assert.equal((await view('staff'))[0].snapshot.content_payload.issues[0].title,'article');
assert.equal((await view('dates'))[0].snapshot.content_payload,undefined);
assert.equal((await view('staff'))[0].snapshot.qa_payload.large,undefined);
assert.equal((await view('share','2026-12-28'))[0].actions.length,0);
assert.equal((await view('share','2026-12-27')).length,0);
await db.exec("update public.hwarang_briefing_revisions set publication_status='hidden'");
for(const kind of ['home','staff','dates','share']) assert.deepEqual(await view(kind,'2026-12-28'),[]);
const row=i=>({event:{event_key:'e'+i,canonical_title:'test',event_status:'active',primary_category:'test',
  first_seen_at:first,last_seen_at:stamp,metadata:{}},update:{revision_id:rev,update_key:'u'+i,
  update_type:'initial',evidence_status:'reported',title:'test',change_summary:'summary',observed_at:stamp,details:{}}});
const save=items=>scalar('workspace_briefing_events($1::jsonb)',[JSON.stringify(items)]);
const chunk=Array.from({length:50},(_,i)=>row(i));
const ids=await save(chunk);
assert.equal(Object.keys(ids).length,50);
assert.deepEqual(await save(chunk),ids);
const repeat=row(0);
repeat.event.first_seen_at=stamp;
repeat.event.primary_category=null;
await save([repeat]);
assert.equal(await scalar("count(*)::int from public.hwarang_briefing_event_updates"),50);
assert.equal(await scalar("count(*)::int from public.hwarang_briefing_events where first_seen_at=$1 and primary_category='test'",[first]),50);
repeat.update.update_key='development';
await save([repeat]);
assert.equal(await scalar("count(*)::int from public.hwarang_briefing_event_updates"),51);
await assert.rejects(()=>save([...chunk,row(50)]));
const bad=row(99);bad.update.evidence_status='invalid';
await assert.rejects(()=>save([row(80),bad]));
assert.equal(await scalar("count(*)::int from public.hwarang_briefing_events"),50);
await db.close();
console.log('Workspace RPC scopes, atomic batch, replay and publication gates passed');
