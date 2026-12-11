import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {PGlite} from './studio_db/node_modules/@electric-sql/pglite/dist/index.js';

const db = new PGlite();
try {
  await db.exec(`
    create schema private;
    create role anon;
    create role authenticated;
    create table public.sales_events(id integer primary key, title text, help text, help_recipient uuid);
    create function private.previous_check() returns trigger language plpgsql as $$begin return new; end$$;
    create trigger sales_support_event after insert or update on public.sales_events
      for each row execute function private.previous_check();
    insert into public.sales_events values (1,'old','historical','00000000-0000-4000-8000-000000000001');
  `);
  await db.exec(readFileSync('supabase/migrations/20261212010000_preserve_event_support.sql','utf8'));
  await db.exec("insert into public.sales_events(id,title) values (2,'ordinary')");
  await assert.rejects(db.exec("insert into public.sales_events(id,help) values (3,'new')"), /종료/);
  await assert.rejects(db.exec("update public.sales_events set help='new' where id=2"), /변경/);
  await assert.rejects(db.exec("update public.sales_events set help_recipient=gen_random_uuid() where id=1"), /변경/);
  await db.exec("update public.sales_events set title='edited',help=null,help_recipient=null where id=1");
  assert.deepEqual((await db.query('select title,help,help_recipient from public.sales_events where id=1')).rows[0],
    {title:'edited',help:'historical',help_recipient:'00000000-0000-4000-8000-000000000001'});
  console.log('Calendar support retirement: new requests rejected, historical values preserved.');
} finally {
  await db.close();
}
