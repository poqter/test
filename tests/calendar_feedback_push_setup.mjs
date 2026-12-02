import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';

const source=readFileSync(new URL('../modules/activity/calendar_view/feedback-push.js',import.meta.url),'utf8');
const html=readFileSync(new URL('../modules/activity/calendar_view/feedback-push.html',import.meta.url),'utf8');
assert.match(html,/<p id="next-step" hidden>/);
assert.match(html,/feedback-push\.js\?v=2/);

function setup({permission='default',answer='granted',embedded=false,missing=false,unsupported=false,fail='',expires=false}={}){
 const elements=Object.fromEntries(['status','enable','disable','next-step','reopen'].map(id=>[id,{dataset:{},disabled:false}]));
 const actions=[];
 const window={isSecureContext:!unsupported,PushManager:{},Notification:{}};
 window.self=window;window.top=embedded?{}:window;
 const navigation={
  serviceWorker:{
   register:async()=>{actions.push('register');if(fail==='browser')throw new Error('private detail');
    return {pushManager:{getSubscription:async()=>null,subscribe:async()=>{actions.push('subscribe');return {endpoint:'https://example.test/synthetic'};}}};},
   ready:Promise.resolve(),
  },
 };
 runInNewContext(source,{
  window,navigator:navigation,location:{hash:missing?'':'#ticket=fake&key=AAAA&api=fake',pathname:'/feedback-push.html'},
  history:{replaceState:(_a,_b,path)=>assert.equal(path,'/feedback-push.html')},
  document:{getElementById:id=>elements[id]},Notification:{permission,requestPermission:async()=>{actions.push('permission');return answer;}},
  fetch:async(_url,init)=>{actions.push('server');assert.equal(JSON.parse(init.body).p_ticket,'fake');if(fail==='network')throw new Error('private detail');return {ok:fail!=='server',json:async()=>!expires};},
  URLSearchParams,AbortSignal,atob,Uint8Array,setTimeout,clearTimeout,
 });
 return {elements,actions,start:()=>elements.enable.onclick()};
}
for(const [config,expected,expectedActions] of [
 [{permission:'denied'},'permission-denied',[]],
 [{answer:'denied'},'permission-denied',['permission']],
 [{answer:'default'},'permission-default',['permission']],
 [{permission:'granted'},'registered',['register','subscribe','server']],
 [{},'registered',['permission','register','subscribe','server']],
 [{fail:'browser'},'subscription-error',['permission','register']],
 [{fail:'network'},'network-error',['permission','register','subscribe','server']],
 [{fail:'server'},'server-error',['permission','register','subscribe','server']],
 [{expires:true},'registration-rejected',['permission','register','subscribe','server']],
 [{missing:true},'link-missing',[]],
 [{embedded:true},'embedded',[]],
 [{unsupported:true},'unsupported',[]],
]){
 const trial=setup(config); await trial.start();
 assert.equal(trial.elements.status.dataset.state,expected);
 assert.deepEqual(trial.actions,expectedActions);
 assert.doesNotMatch(trial.elements.status.textContent,/private detail/);
 assert.equal(trial.elements['next-step'].hidden,expected==='registered');
}
console.log('PASS: browser permission, dismissed request, support, enrollment and network errors render distinct guidance without duplicate requests');
