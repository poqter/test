// Synthetic Auth statements in an isolated PostgreSQL engine. No live accounts or mail.
import {PGlite} from './studio_db/node_modules/@electric-sql/pglite/dist/index.js';
import {readFileSync} from 'node:fs';
import {randomUUID} from 'node:crypto';
import assert from 'node:assert/strict';

const db = new PGlite();
const admin = randomUUID(), user = randomUUID(), peer = randomUUID();
const sql = name => readFileSync(new URL('../supabase/migrations/' + name, import.meta.url), 'utf8');
const query = (q, args=[]) => db.query(q, args).then(v=>v.rows);
await db.exec(`
    create role anon; create role authenticated; create role service_role bypassrls;
    create schema auth; create schema private;
    create table auth.users(id uuid primary key, email text, encrypted_password text, raw_app_meta_data jsonb);
    create table public.profiles(id uuid primary key, login_id text, role text, is_active boolean, auth_email text);
    create table public.hwarang_app_access(user_id uuid,app_code text,is_enabled boolean);
    create table public.hwarang_app_launch_tickets(user_id uuid);
    create table public.sales_devices(owner uuid);
    grant all on all tables in schema public to service_role;
    create function public.get_hwarang_login_bootstrap(p_login_id text)
        returns table(user_id uuid, auth_email text, is_active boolean)
        language sql stable as $$select id,auth_email,is_active from public.profiles where login_id=p_login_id$$;
`);
await db.exec(sql('19_Account_Security.sql'));
const devices = sql('30_Sales_Activity.sql');
await db.exec(devices.slice(devices.indexOf('create function private.sales_revoke_device()'),
    devices.indexOf('execute function private.sales_revoke_device();') + 'execute function private.sales_revoke_device();'.length));
for (const [uid,login,role] of [[admin,'manager','super_admin'],[user,'member','user'],[peer,'peer','admin']]) {
    await query('insert into auth.users values ($1,$2,$3,null)',[uid,login+'@example.invalid','fixture']);
    await query('insert into public.profiles values ($1,$2,$3,true,$4)',[uid,login,role,login+'@example.invalid']);
    await query("insert into public.hwarang_app_access values ($1,'workspace',true)",[uid]);
    await query('insert into public.sales_devices values ($1)',[uid]);
    await query('insert into public.hwarang_app_launch_tickets values ($1)',[uid]);
}
await db.exec(sql('20261221053305_workspace_account_recovery.sql'));
const start=(id,who=admin,action='temporary',login='member',target=user) =>
    query("select public.begin_hwarang_recovery($1,$2,$3,$4,$5,'대면 확인','forgot') as receipt",
        [id,who,target,login,action]).then(rows=>rows[0].receipt);
const bootstrap=()=>query("select * from public.hwarang_login_with_recovery('member')").then(r=>r[0]);
const audit=()=>query('select * from public.hwarang_account_recovery_audit order by created_at');
const change = async (id,field='encrypted_password',value=randomUUID()) => {
    // GoTrue issues two statements in one transaction.
    await db.exec('begin');
    try {
        await query('update auth.users set '+field+'=$1 where id=$2',[value,user]);
        await query("update auth.users set raw_app_meta_data=jsonb_build_object('hw_recovery_receipt',$1::text) where id=$2",[id,user]);
        await db.exec('commit');
    } catch (e) { await db.exec('rollback'); throw e; }
};
for (const role of ['anon','authenticated']) {
    await db.exec('set role '+role);
    await assert.rejects(bootstrap,/permission denied/);
    await assert.rejects(()=>start(randomUUID()),/permission denied/);
    await assert.rejects(audit,/permission denied/);
    await db.exec('reset role');
}
await db.exec('set role service_role');
assert.equal((await bootstrap()).temporary_key,null);
await assert.rejects(()=>start(randomUUID(),peer),/SUPER_ADMIN_REQUIRED/);
await assert.rejects(()=>start(randomUUID(),admin,'temporary','manager',admin),/INVALID_RECOVERY/);
await assert.rejects(()=>start(randomUUID(),admin,'temporary','wrong'),/WORKSPACE_ACCESS_REQUIRED/);
await query('update public.profiles set is_active=false where id=$1',[user]);
await assert.rejects(()=>start(randomUUID()),/WORKSPACE_ACCESS_REQUIRED/);
await query('update public.profiles set is_active=true where id=$1',[user]);
const id=randomUUID(), reservation=await start(id);
await assert.rejects(()=>start(id),/RECOVERY_ALREADY_SUBMITTED/);
await assert.rejects(()=>start(randomUUID()),/RECOVERY_IN_PROGRESS/);
assert.equal((await bootstrap()).temporary_key,null);
await db.exec('reset role');
await query("update public.profiles set role='admin' where id=$1",[admin]);
await assert.rejects(()=>change(id),/INVALID_RECOVERY_RECEIPT/);
assert.equal((await query('select encrypted_password from auth.users where id=$1',[user]))[0].encrypted_password,'fixture');
await query("update public.profiles set role='super_admin' where id=$1",[admin]);
await change(id);
await db.exec('set role service_role');
const active=await bootstrap();
assert.equal(active.temporary_key,reservation.temporary_key);
const issued=(await audit())[0];
assert.equal(issued.status,'applied');
assert.equal(+issued.expires_at - +issued.applied_at,86400000);
for (const table of ['sales_devices','hwarang_app_launch_tickets']) {
    const rows=await query('select * from public.'+table);
    assert.equal(rows.length,2);
    assert.ok(rows.every(r=>(r.owner||r.user_id)!==user));
}
await assert.rejects(()=>query('insert into public.hwarang_app_launch_tickets values ($1)',[user]),/PASSWORD_CHANGE_REQUIRED/);
await db.exec('reset role');
const elapse=()=>db.exec("update public.hwarang_account_recovery_audit set created_at=created_at-interval '3 minutes'");
await elapse();
const reissued=randomUUID();
await start(reissued); await change(reissued);
assert.notEqual((await bootstrap()).temporary_key,active.temporary_key);
assert.equal((await audit())[0].temporary_key,null);
await elapse();
const emailReq=randomUUID();
await start(emailReq,admin,'email');
await change(emailReq,'email','new@example.invalid');
assert.equal((await bootstrap()).auth_email,'new@example.invalid');
assert.ok((await bootstrap()).temporary_key);
await query("update auth.users set encrypted_password='fixture-final' where id=$1",[user]);
assert.equal((await bootstrap()).temporary_key,null);
assert.ok((await audit()).every(r=>!r.temporary_key));
await query('insert into public.hwarang_app_launch_tickets values ($1)',[user]);
await query("update auth.users set encrypted_password='ordinary' where id=$1",[peer]);
assert.equal((await audit()).length,3);
await db.close();
console.log('PASS role isolation, receipt binding, rollback, reissue, expiry, email sync, device and ticket revocation, new password');
