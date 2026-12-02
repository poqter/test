import {unseal, seal} from '../hwarang-kakao/crypto.mjs';
import {sendMemo, refreshToken, template} from '../hwarang-kakao/kakao-api.mjs';

const env=(name:string)=>Deno.env.get(name) || '';
const api=env('SUPABASE_URL')+'/rest/v1/rpc/';
const service=env('SUPABASE_SERVICE_ROLE_KEY');
const calendar='https://hwarang-calendar.streamlit.app/calendar?view=mobile-calendar&feedback=inbox';
async function rpc(name:string,body:Record<string,unknown>={}){
 const res=await fetch(api+name,{method:'POST',headers:{apikey:service,Authorization:'Bearer '+service,'Content-Type':'application/json'},body:JSON.stringify(body),signal:AbortSignal.timeout(8000)});
 if(!res.ok)throw Error('RPC failed');
 const raw=await res.text();return raw?JSON.parse(raw):null;
}
Deno.serve(async req=>{
 if(req.method!=='POST')return new Response(null,{status:405});
 const bearer=req.headers.get('X-Feedback-Worker')||'';
 if(!/^[a-f0-9]{64}$/.test(bearer)||!await rpc('feedback_dispatch_authorized',{p_bearer:bearer}))return new Response(null,{status:403});
 const due=await rpc('feedback_dispatch_due');
 const start=Date.now();
 for(const item of due){
  if(Date.now()-start>30000)break;
  if(item.channel!=='kakao')continue;
  const job=await rpc('calendar_feedback_claim',{p_batch:item.batch,p_channel:item.channel});
  if(!job)continue;
  let state='skipped',attempted=false;
  try{
   const args={p_attempt:job.attempt_id};
   const ctx=await rpc('feedback_dispatch_context',args);
   if(ctx&&env('KAKAO_MULTI_ENABLED')==='true'&&(await rpc('kakao_service_gate'))?.enabled){
    let token=await unseal(ctx.encrypted_tokens,env('KAKAO_MULTI_TOKEN_KEY'),job.recipient,ctx.generation);
    if(token.expires_at<=Date.now()+300000){
     token=await refreshToken(fetch,{clientId:env('KAKAO_REST_API_KEY'),clientSecret:env('KAKAO_CLIENT_SECRET')},token);
     const cipher=await seal(token,env('KAKAO_MULTI_TOKEN_KEY'),job.recipient,ctx.generation);
     if(!await rpc('kakao_service_rotate',{p_owner:job.recipient,p_generation:ctx.generation,p_previous_cipher:ctx.encrypted_tokens,p_new_cipher:cipher}))throw Error('Connection changed');
    }
    const current=await rpc('feedback_dispatch_context',args);
    if(current?.generation===ctx.generation){
     const activity=job.is_reply?'피드백에 새 답변 ':'일정에 새 피드백 ';
     const message=template('화랑 캘린더\n'+String(job.title).slice(0,80)+' '+activity+job.count+'건이 있습니다.',calendar);
     message.button_title='피드백 보기';attempted=true;
     await sendMemo(fetch,token.access_token,message);state='accepted';
    }
   }
  }catch{state=attempted?'uncertain':'failed'}
  await rpc('feedback_dispatch_finish',{p_attempt:job.attempt_id,p_state:state});
 }
 return Response.json({ok:true});
});
