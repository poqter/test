// Isolated PostgreSQL. No real accounts or network calls.
import { PGlite } from '@electric-sql/pglite';
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';

const db=new PGlite();
const uid=i=>'10000000-0000-4000-8000-'+String(i).padStart(12,'0');
const [owner,a,b,c,inactive,admin]=[1,2,3,4,5,6].map(uid);
const reader='workspace.contract_image_excel', manage='workspace.briefing_manage';
const migration=readFileSync(new URL('../../supabase/migrations/20261230000100_workspace_access_console.sql',import.meta.url),'utf8');
await db.exec(`create role anon;create role authenticated;create role service_role;
create table profiles(id uuid primary key,role text,is_active boolean);
create table hwarang_permissions(permission_code text primary key,app_code text,default_granted boolean,sort_order int default 0,display_name text,is_active boolean default true,updated_at timestamptz);
create table hwarang_user_permissions(user_id uuid,permission_code text,is_allowed boolean,updated_by uuid,updated_at timestamptz, primary key(user_id,permission_code));
create table hwarang_app_access(user_id uuid,app_code text,is_enabled boolean,updated_at timestamptz,primary key(user_id,app_code));
create table hwarang_admin_audit_log(actor_user_id uuid,target_user_id uuid,action text,details jsonb);
insert into profiles values ('${owner}','super_admin',true),('${a}','user',true),('${b}','user',true),('${c}','user',true),('${inactive}','user',false),('${admin}','super_admin',true);
insert into hwarang_app_access select id,'workspace',true from profiles;
insert into hwarang_permissions(permission_code,app_code,default_granted) values
 ('${reader}','workspace',false),('workspace.remodeling','workspace',false),('workspace.performance_management','workspace',false),('workspace.comparison_tools','workspace',false),('${manage}','workspace',false),('academy.assessment','academy',true),('academy.new_hire','academy',false);
insert into hwarang_user_permissions(user_id,permission_code,is_allowed) values ('${a}','${reader}',false),('${b}','${manage}',true);`);
await db.exec(migration);
const val=async(sql,params=[])=>Object.values((await db.query(sql,params)).rows[0])[0];
const permission=(user,code)=>val('select exists(select 1 from get_hwarang_effective_permissions($1) where permission_code=$2)',[user,code]);
const save=(actor,target,before,after)=>val('select admin_save_workspace_access($1,$2,$3,$4)',[actor,target,before,after]);
const bulk=(actor,users,patch,review=null)=>val('select admin_workspace_bulk_access($1,$2,$3,$4)',[actor,users,patch,review]);
const audit=()=>val('select count(*)::int from hwarang_admin_audit_log');

await db.exec(`alter table hwarang_permissions add column group_label text, add column description text;
alter table hwarang_admin_audit_log add column id bigserial, add column created_at timestamptz default clock_timestamp();
create table organization_units (id uuid, name text, unit_type text,parent_id uuid);
create table sales_team_assignments (member uuid primary key,leader uuid);
create view profiles_admin_view as select id user_id, role system_role_code, is_active,'테스트' display_name,id::text login_id,
 null::uuid organization_unit_id, 'FP' position_name,'fp' position_code,true workspace_access,true academy_access,
 exists(select 1 from hwarang_app_access where user_id=id and app_code='calculator' and is_enabled) calculator_access from profiles;
insert into hwarang_permissions(permission_code,app_code,default_granted)
  values ('workspace.customer_materials','workspace',true),('workspace.coverage_analysis','workspace',true),('workspace.performance_basic','workspace',true);
insert into hwarang_user_permissions(user_id,permission_code,is_allowed) values ('${a}','workspace.customer_materials',false);`);
await db.exec(readFileSync(new URL('../../supabase/migrations/20261230000200_workspace_menu_access.sql',import.meta.url),'utf8'));
const directory=(actor=owner)=>val('select admin_workspace_directory45($1)',[actor]);
const write=(rows,actor=owner)=>val('select admin_commit_menu_edits($1,$2)',[actor,JSON.stringify(rows)]);
const set=(uid,k,on)=>({uid,before:{[k]:!on},after:{[k]:on}});
const product='workspace.menu_product_compare', builder='workspace.menu_comparison_builder', review='workspace.menu_coverage_proposal';
assert.equal((await directory()).users.length,3);
assert.equal((await val('select workspace_editable_keys45()')).length,22);
for(const role of ['anon','authenticated'])for(const f of ['admin_workspace_directory45','admin_commit_menu_edits','workspace_editable_keys45'])
 assert.equal(await val("select has_function_privilege($1::name,oid,'EXECUTE') from pg_proc where proname=$2",[role,f]),false);
assert.equal(await permission(a,product),false);
assert.equal(await permission(b,product),true);
assert.equal(await permission(a,reader),false);
assert.equal(await permission(owner,review),true);
assert.equal(await permission(b,review),false);
await assert.rejects(save(owner,b,{[review]:false},{[review]:true}),/INVALID_PERMISSION/);
await assert.rejects(directory(a),/SUPER_ADMIN_REQUIRED/);
await assert.rejects(write([set(a,product,true)],a),/SUPER_ADMIN_REQUIRED/);
for(const bad of [manage,review,'app.workspace','app.academy','workspace.customer_materials','role']){
 await assert.rejects(write([set(a,bad,true)]),/INVALID_PERMISSION/);
}
for(const bad of [owner,admin,inactive]) await assert.rejects(write([set(bad,reader,false)]),/STALE_PERMISSION/);
await assert.rejects(write([set(a,reader,true),set(a,product,true)]),/INVALID_PERMISSION/);
await assert.rejects(write([set(a,product,true),set(b,product,true)]),/STALE_PERMISSION/);
assert.equal(await permission(a,product),false);
assert.equal(await audit(),0);
assert.deepEqual(await write([set(a,product,true),set(b,'app.calculator',true)]),{users:2,changes:2});
assert.equal(await permission(a,product),true);
assert.equal(await permission(a,builder),false);
assert.equal(await permission(b,manage),true);
assert.equal(await audit(),2);
const snapshot=await directory();
assert(snapshot.users.find(u=>u.uid===b).permissions.includes('app.calculator'));
const h=snapshot.history.find(x=>x.uid===a);
const restore={uid:a,before:h.after,after:h.before,revertId:h.id};
await write([restore]);
assert.equal(await permission(a,product),false);
await write([set(a,product,true)]);
await assert.rejects(write([restore]),/STALE_PERMISSION/);
assert.equal(await audit(),4);
await save(owner,admin,{[review]:true},{[review]:false});
assert.equal(await permission(admin,review),false);
console.log("PASS 23 menus, legacy denials, isolated overrides, super-only, stale rollback, app flags, audit and undo");
await db.close();
