import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {stripTypeScriptTypes} from 'node:module';
import {seal} from '../supabase/functions/hwarang-kakao/crypto.mjs';

const worker = new URL('../supabase/functions/calendar-feedback-dispatch/index.ts',import.meta.url);
const source = stripTypeScriptTypes(await readFile(worker,'utf8')).replaceAll(
  /from '([^']+)'/g, (_, path) => "from '"+new URL(path,worker).href+"'"
);
const previousDeno = globalThis.Deno, previousFetch = globalThis.fetch;
const secret = 'synthetic-secret-for-offline-test-only';
const cipher = await seal({access_token:'synthetic-token',expires_at:Date.now()+600000},secret,'manager',1);
let handler;
const calls=[];
const sent=[];
const bearer='a'.repeat(64);
try {
  globalThis.Deno={
    env:{get:name=>({SUPABASE_URL:'https://db.invalid',SUPABASE_SERVICE_ROLE_KEY:'synthetic',KAKAO_MULTI_ENABLED:'true',KAKAO_MULTI_TOKEN_KEY:secret})[name]},
    serve:fn=>{ handler=fn; },
  };
  globalThis.fetch=async (input,opts)=>{
    const url=new URL(input),method=url.pathname.split('/').at(-1);
    if (url.hostname==='kapi.kakao.com') {
      sent.push(JSON.parse(opts.body.get('template_object')));
      return Response.json({result_code:0});
    }
    assert.equal(url.hostname,'db.invalid','no browser-push requests');
    calls.push([method,JSON.parse(opts.body)]);
    switch(method) {
      case 'feedback_dispatch_authorized': return Response.json(true);
      case 'feedback_dispatch_due': return Response.json([{batch:'obsolete',channel:'push'},{batch:'reply',channel:'kakao'}]);
      case 'calendar_feedback_claim': return Response.json({attempt_id:'attempt',recipient:'manager',title:'Synthetic',count:1,is_reply:true});
      case 'feedback_dispatch_context': return Response.json({encrypted_tokens:cipher,generation:1});
      case 'kakao_service_gate': return Response.json({enabled:true});
      case 'feedback_dispatch_finish': return new Response(null,{status:204});
      default: assert.fail('unexpected RPC '+method);
    }
  };
  await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
  assert.equal((await handler(new Request('https://worker.invalid',{method:'POST'}))).status,403);
  assert.equal(calls.length,0,'missing worker authorization never queries the queue');
  assert.equal((await handler(new Request('https://worker.invalid',{method:'POST',headers:{'X-Feedback-Worker':bearer}}))).status,200);
  assert.deepEqual(calls.filter(x=>x[0]==='calendar_feedback_claim'),[['calendar_feedback_claim',{p_batch:'reply',p_channel:'kakao'}]]);
  assert.deepEqual(calls.at(-1),['feedback_dispatch_finish',{p_attempt:'attempt',p_state:'accepted'}]);
  assert.equal(sent.length,1);
  assert.match(sent[0].text,/피드백에 새 답변 1건/);
} finally {
  globalThis.fetch=previousFetch;
  if(previousDeno===undefined) delete globalThis.Deno; else globalThis.Deno=previousDeno;
}
console.log('PASS: authorized Kakao delivery survives; legacy browser push cannot run');
