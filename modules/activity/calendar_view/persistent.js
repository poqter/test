const calendarMetrics=[];
const calendarClock=()=>typeof performance!=='undefined'?performance.now():Date.now();
function calendarMeasure(stage,started,ok=true,count=0){
 calendarMetrics.push({stage,ms:Math.round((calendarClock()-started)*100)/100,ok,count});
 if(calendarMetrics.length>100)calendarMetrics.shift();
}
// Explicit entrance: run after the synchronous form build, without delaying focus.
function showCalendarDialog(panel){
 panel.showModal();
 queueMicrotask(()=>{
  if(!panel.isConnected||!panel.open||matchMedia('(prefers-reduced-motion: reduce)').matches||typeof panel.animate!=='function')return;
  const style=getComputedStyle(panel),duration=parseFloat(style.getPropertyValue('--calendar-enter'))||180;
  const shift=style.getPropertyValue('--calendar-shift').trim()||'0px';
  const animation=panel.animate([{opacity:0,transform:`translateY(${shift})`},{opacity:1,transform:'translateY(0)'}],{duration,easing:style.getPropertyValue('--calendar-ease').trim()||'ease'});
  panel.addEventListener('close',()=>animation.cancel(),{once:true});
 });
}
// Let native dialog close release focus immediately while its exit transition finishes.
function retireDialog(node){
 node.inert=true;node.setAttribute('aria-hidden','true');node.style.pointerEvents='none';
 if(matchMedia('(prefers-reduced-motion: reduce)').matches){node.remove();return}
 const exitMs=parseFloat(getComputedStyle(node).getPropertyValue('--calendar-exit'))||0;
 setTimeout(()=>{if(!node.open)node.remove()},exitMs+40);
}
/* One mounted calendar. Navigation and form lifetime belong to the browser.
 * Commands are serialized; only server-acknowledged saves are shown as saved.
 * Data never enters localStorage; existing preference keys remain unchanged.
 */
let calendarLayoutReady=false,calendarBoot=null,calendarLoading=false,calendarLoadError=false,calendarQueue=[],calendarFlight=null,calendarSeq=0,calendarVisible=true,calendarPanel=null,calendarDraft=null,calendarDrafts=new Map(),calendarChange=null,calendarEpoch=0,calendarMemory=null;
const calendarCache=new Map();
function discardQueuedCalendarReads(predicate){
 const obsolete=calendarQueue.filter(predicate);calendarQueue=calendarQueue.filter(q=>!predicate(q));
 obsolete.forEach(q=>q.reject(Error('조회 화면이 변경됐습니다.')));
}
function rpc(op,args={},options={}){
 if(op==='load')discardQueuedCalendarReads(q=>q.op==='load');
 if(options.detailNavigation){
  const key=JSON.stringify([calendarEpoch,calendarBoot.uid,calendarBoot.access,args]);
  const reads=new Set(['load','detail','detail_contracts']);
  const pending=[calendarFlight,...calendarQueue].filter(Boolean);
  const same=!pending.some(q=>!reads.has(q.op))&&pending.find(q=>q.detailNavigation&&q.detailKey===key);
  discardQueuedCalendarReads(q=>q.detailNavigation&&q!==same);
  if(same)return same.promise;
  options={...options,detailKey:key};
 }
 const q={nonce:crypto.randomUUID(),op,args,...options};
 q.promise=new Promise((resolve,reject)=>Object.assign(q,{resolve,reject}));
 calendarQueue.push(q);sendNext();return q.promise;
}
function sendNext(){
 if(calendarFlight||!calendarQueue.length)return;
 const q=calendarFlight=calendarQueue.shift();
 post('streamlit:setComponentValue',{value:{action:'rpc',value:{op:q.op,args:q.args},nonce:q.nonce},dataType:'json'});
 q.timer=setTimeout(()=>{
  calendarStatus('응답을 기다리는 중입니다. 현재 화면과 입력은 유지됩니다.');
  const notice=el('div','','draft-notice');notice.dataset.request=q.nonce;notice.append(el('p','연결이 지연되고 있습니다. 입력은 유지됩니다.'),button('연결 다시 확인',()=>{q.attempt=(q.attempt||0)+1;post('streamlit:setComponentValue',{value:{action:'rpc',value:{op:q.op,args:q.args},nonce:q.nonce,attempt:q.attempt},dataType:'json'})}));
  (calendarPanel?.querySelector('.panel-content')||document.getElementById('agenda')).prepend(notice);
 },15000);
}
function calendarStatus(text){document.getElementById('refreshing').textContent=text||''}
function receiveCalendar(a){
 document.body.dataset.shellFirst=a.shellFirst?"true":"false";
 const hostEntering=typeof receiveHost==='function'?receiveHost(a):false;
 if(a.hosted&&!a.hostActive)return;
 if(!a.boot)return;
 fitCalendar();
 if(calendarBoot&&(calendarBoot.uid!==a.boot.uid||calendarBoot.access!==a.boot.access||(latest.mobileSession?.viewScope||'daily')!==(a.mobileSession?.viewScope||'daily'))){calendarEpoch++;calendarSeq++;if(typeof resetCalendarSearch==='function')resetCalendarSearch();recipientFlight=null;stopRealtime();calendarCache.clear();calendarDrafts.clear();if(calendarPanel)calendarPanel.close();calendarBoot=null;context=null;lastRender=null;}
 if(!calendarBoot){
  calendarBoot=a.boot;
  feedbackPending=false;
  setTimeout(refreshFeedbackBadge,0);
  try{parent.__hwarangCalendarMemory??={};calendarMemory=parent.__hwarangCalendarMemory[calendarBoot.uid]??={drafts:new Map()};calendarDrafts=calendarMemory.drafts; const accessKey=JSON.stringify([a.boot.access,a.mobileSession?.viewScope||'daily']);if(calendarMemory.access!==accessKey){calendarMemory.cache=new Map();calendarMemory.view=null;calendarMemory.access=accessKey;}for(const [k,v] of calendarMemory.cache||[])calendarCache.set(k,v);}catch{}
  const shellView=a.hosted&&latest?{day:latest.day,mode:latest.mode}:{};
  latest={...a.boot,...shellView,hideMobileApp:a.hideMobileApp,mobileSession:a.mobileSession};
  const remembered=a.boot.widgetDay||a.boot.briefingEntry?null:calendarMemory?.view;if(remembered){calendarBoot.team=remembered.team;calendarBoot.member=calendarBoot.members[remembered.member]?remembered.member:null;latest={...latest,day:remembered.day,mode:remembered.mode};selected=remembered.selected;context=latest.mode+latest.day}
  loadPrefs(latest);
  const [first,last]=desiredRange();
  const fresh=a.boot.ready!==false&&a.bootFresh&&!remembered&&first===a.boot.rangeStart&&last===a.boot.rangeEnd;
  calendarLoading=!fresh;
  if(fresh)calendarCache.set(rangeKey(first,last),a.boot);
  loadMonthWeekStart(latest.mobileSession,{renderLoading:false});
  if(fresh)render(latest);else reloadCalendar();
  setTimeout(()=>{frameViewport='';fitCalendar();calendarLayoutReady=true},150);
 }else{latest.mobileSession=a.mobileSession;latest.hideMobileApp=a.hideMobileApp;syncConfig=latest;configureRealtime(latest);if(hostEntering){calendarLoading=true;reloadCalendar();}}
 if(a.feedbackEntry&&a.feedbackEntry!==lastFeedbackEntry){
  lastFeedbackEntry=a.feedbackEntry;setTimeout(()=>openFeedbackInbox(false,true,true),0);
 }
 const r=a.reply,q=calendarFlight;
 if(r&&q&&r.nonce===q.nonce){clearTimeout(q.timer);document.querySelectorAll('[data-request]').forEach(n=>{if(n.dataset.request===q.nonce)n.remove()});calendarFlight=null;r.ok?q.resolve(r.result):q.reject(Error(r.error||'요청을 완료하지 못했습니다.'));sendNext()}
 if(a.changeNonce&&calendarChange!==a.changeNonce){calendarChange=a.changeNonce;refreshFeedbackBadge();reloadCalendar(true)}
}
function rangeKey(first,last){return [first,last,calendarBoot.team,calendarBoot.member||'',latest.mobileSession?.viewScope||'daily'].join('|')}
function desiredRange(){const d=date(latest.day);let first;
 if(latest.mode==='월간'){first=monthGridStart(latest.day,prefs.showWeekends||Boolean(calendarSearchFocus&&isWeekend(calendarSearchFocus.day)));return [iso(first),iso(add(first,41))]}
 first=add(d,-((d.getUTCDay()+6)%7));return [iso(add(first,-7)),iso(add(first,13))];}
const calendarLoads=new Map(),calendarLoadControllers=new Map();
async function reloadCalendar(force=false){
 // A confirmed write or external change must not join a pre-change request.
 if(force)calendarEpoch++;
 const seq=++calendarSeq,[first,last]=desiredRange(),key=rangeKey(first,last),epoch=calendarEpoch;
 const cached=calendarCache.get(key),team=calendarBoot.team,member=calendarBoot.member;
 if(cached&&!cached.movePending&&!force){calendarLoading=false;render({...latest,...cached,day:latest.day,mode:latest.mode});calendarStatus('최신 일정 확인 중…');}
 calendarLoading=!cached||!!cached.movePending;calendarLoadError=false;if(calendarLoading)calendarStatus('일정을 불러오는 중…');render(latest);
 try{
  const flightKey=[epoch,calendarBoot.uid,calendarBoot.access,key].join('|');
  // Superseded reads may be aborted; writes stay on the serialized RPC queue.
  for(const [oldKey,controller] of calendarLoadControllers){if(oldKey!==flightKey){controller.abort();calendarLoadControllers.delete(oldKey);calendarLoads.delete(oldKey)}}
  let flight=calendarLoads.get(flightKey);
  if(!flight){
   const controller=calendarBoot.fast?new AbortController():null;
   if(controller)calendarLoadControllers.set(flightKey,controller);
   flight=calendarBoot.fast?loadPayload(first,last,team,member,cached,controller):rpc('load',{first,last,team,member});
   calendarLoads.set(flightKey,flight);
   flight.finally(()=>{if(calendarLoads.get(flightKey)===flight)calendarLoads.delete(flightKey);if(calendarLoadControllers.get(flightKey)===controller)calendarLoadControllers.delete(flightKey)}).catch(()=>{});
  }
  const data=await flight;
  if(epoch!==calendarEpoch)return;
  delete data.movePending;calendarCache.set(key,data);while(calendarCache.size>8)calendarCache.delete(calendarCache.keys().next().value);
  if(calendarMemory)calendarMemory.cache=new Map(calendarCache);
  if(seq!==calendarSeq)return;
  calendarLoading=false;calendarLoadError=false;render({...latest,...data});calendarStatus('');if(signalPending)checkSync();
 }catch(e){if(seq===calendarSeq&&epoch===calendarEpoch){calendarLoading=false;calendarLoadError=true;calendarStatus(e.message);render(latest)}}
}
async function loadPayload(first,last,team,member,cached=null,requestController=null){
 const started=calendarClock();let succeeded=false;
 const requestEpoch=calendarEpoch,session=latest.mobileSession,controller=requestController||new AbortController(),timeout=setTimeout(()=>controller.abort(),15000);
 try{
  const response=await fetch(session.url+'/rest/v1/rpc/sales_calendar_compact',{method:'POST',headers:{apikey:session.key,Authorization:'Bearer '+session.token,'Content-Type':'application/json','X-Hwarang-View-Scope':session.viewScope||'daily'},body:JSON.stringify({first_day:first,last_day:last,p_member:member||null,p_team:!!team,p_known:cached?.versions||null}),signal:controller.signal});
  if(!response.ok){if(requestEpoch===calendarEpoch){if(response.status===401)calendarAction('reauth');if(response.status===401||response.status===403){calendarCache.clear();if(typeof resetCalendarSearch==='function')resetCalendarSearch();if(calendarMemory)calendarMemory.cache=new Map();latest={...latest,events:[],roster:{}};}}throw Error('일정을 불러오지 못했습니다. 다시 확인해 주세요.');}
  const data=await response.json();succeeded=true;calendarMeasure("payload_rows",calendarClock(),true,(data.rows||[]).length);
  if(data.unchanged&&cached)return {...cached,versions:data.versions,syncStamp:data.stamp};
  const details=new Map(data.rows.map(r=>[r.id,r])),branch=Object.fromEntries(data.branch.map(r=>[r.member,r.label]));
  const rows=data.compact||member?data.rows:data.summary.map(r=>details.get(r.id)||r);
  const now=new Date(),kst=new Date(now.getTime()+9*3600000).toISOString(),today=kst.slice(0,10),clock=kst.slice(11,19);
  let events=rows.sort((a,b)=>(a.day+(a.start_time||'')+a.id).localeCompare(b.day+(b.start_time||'')+b.id)).map(r=>{
   const displayKind=['제안','청약'].includes(r.kind)?'PC':r.kind;
   const owner=r.common?'지점 공통':branch[r.owner]||calendarBoot.members[r.owner]||'구성원',stamp=(r.start_time||(r.time_pending?'시간 미정':'종일')).slice(0,5);
   const overdue=r.status==='예정'&&(r.day<today||r.day===today&&r.start_time&&r.start_time<clock);
   let label=r.kind==='휴무'?owner+' · 휴무':stamp+' · '+displayKind+' · '+owner+' · '+(overdue?'결과 미입력':r.status);
   if(r.companion)label+=' · 동행 '+(branch[r.companion]||'');if(r.help)label+=' · 지원 요청';
   const seconds=r.start_time?(new Date(r.day+'T'+r.start_time+'+09:00')-now)/1000:-1;
   return {start:r.start_time,timePending:!!r.time_pending,place:r.place||'',status:r.status,revision:r.revision,id:r.id,day:r.day,kind:displayKind,member:r.owner,common:!!r.common,ownerName:owner,title:r.kind==='휴무'?'휴무':r.title||r.kind,allDay:!r.start_time,short:r.kind==='휴무'?(team?owner+' · 휴무':'휴무'):(r.title||r.kind)+(team?' · '+owner:''),label,done:r.kind!=='휴무'&&r.status==='완료',soon:r.day===today&&r.status==='예정'&&seconds>=0&&seconds<=1800,readable:data.compact?!!r.readable:details.has(r.id)};
  });
  if(cached&&data.replaceFirst)events=[...cached.events.filter(e=>e.day<data.replaceFirst||e.day>data.replaceLast),...events];
  return {versions:data.versions,events,rangeStart:first,rangeEnd:last,syncUnit:data.unit,syncStamp:data.stamp,scopeLabel:member?calendarBoot.members[member]:team?(calendarBoot.viewLabel||'지점 일정'):'내 일정',roster:team||member?Object.fromEntries(Object.entries(branch).filter(([u])=>!member||u===member)):{}};
 }finally{clearTimeout(timeout);calendarMeasure(cached?"range_revalidate":"range_initial",started,succeeded)}
}
function calendarAction(action,value){
 if(!calendarBoot){
  if(latest&&(action==='mode'||action==='date')){latest={...latest,[action==='mode'?'mode':'day']:value};context=null;render(latest);}
  return;
 }
 if(typeof workspaceHost!=='undefined'&&workspaceHost&&(workspaceHost.pending()||!parentVisible)&&action!=='reauth')return;
 if(action==='mode'||action==='date'){
  if(typeof calendarSearchFocus!=='undefined')calendarSearchFocus=null;
  selectedByUser=null;
  const previousRange=rangeKey(...desiredRange());
  if(action==='mode'){latest={...latest,mode:value,day:selected||latest.day};}
  else latest={...latest,day:value};
  selected=latest.day;context=null;
  const nextRange=rangeKey(...desiredRange());
  if(previousRange===nextRange&&realtimeReady&&!syncBusy&&!syncFailed&&!pendingRefresh&&!signalPending&&!calendarLoading&&!calendarLoadError&&calendarCache.has(nextRange)&&!calendarCache.get(nextRange).movePending){
   render(latest);return;
  }
  calendarLoading=true;render(latest);reloadCalendar();return;
 }
 if(action==='weekends'){render(latest);if(latest.mode==='월간'&&monthWeekStart===0)reloadCalendar();return}
 if(action==='new'){openEditor(null,'new',value||selected);return}
 if(action==='event'){dayListReturn=null;openDetail(value);return}
 if(action==='scope'){document.querySelector('.member-search input')?.focus();return}
 if(action==='refresh'){reloadCalendar(true);return}
 if(action==='reauth'){if(calendarFlight){setTimeout(()=>calendarAction('reauth'),1000);return}post('streamlit:setComponentValue',{value:{action:'reauth',nonce:crypto.randomUUID()},dataType:'json'});return}
}
function createPanel(title, spacious=false){
 dismissCloseConfirm();
 document.querySelectorAll('dialog.calendar-panel:not([open]),dialog.calendar-close-confirm:not([open])').forEach(node=>node.remove());
 if(calendarPanel){calendarPanel.remove();calendarPanel=null;}
 const returnFocus=document.activeElement;
 try{const fab=parent.document.querySelector('.mobile-new-event');if(fab)fab.style.visibility='hidden'}catch{}
 const panel=calendarPanel=el('dialog','','calendar-panel');panel.setAttribute('aria-label',title);
 if(spacious&&document.body.dataset.shellFirst==='true')panel.classList.add('calendar-spacious');
 const head=el('div','','panel-head'),body=el('div','','panel-content');head.append(el('h3',title),button('×',()=>closePanel(),'','팝업 닫기'));panel.append(head,body);document.body.append(panel);
 let backdropDown=false;
 const outside=e=>{const b=panel.getBoundingClientRect();return e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom};
 panel.addEventListener('pointerdown',e=>{backdropDown=e.target===panel&&outside(e)});
 panel.addEventListener('click',e=>{if(backdropDown&&e.target===panel&&outside(e))closePanel();backdropDown=false});
 panel.addEventListener('cancel',e=>{e.preventDefault();closePanel()});panel.addEventListener('close',()=>{retireDialog(panel);if(calendarPanel===panel)calendarPanel=null;try{const fab=parent.document.querySelector('.mobile-new-event');if(fab)fab.style.visibility=''}catch{}returnFocus?.focus({preventScroll:true})});showCalendarDialog(panel);calendarDraft=null;
 return body;
}
let calendarCloseConfirm=null;
function dismissCloseConfirm(){
 const box=calendarCloseConfirm;if(!box)return;
 calendarCloseConfirm=null;box.close();retireDialog(box);
}
function closePanel(){
 const scope=calendarPanel?.seriesScopeDialog;
 if(scope?.open){if(!scope.dataset.busy)scope.close();return}
 if(calendarPanel?.dataset.busy)return;
 if(calendarCloseConfirm)return;
 if(calendarDraft&&calendarDraft.dirty){
  const panel=calendarPanel,draft=calendarDraft,focus=document.activeElement;
  const box=calendarCloseConfirm=el('dialog','','calendar-close-confirm');
  box.setAttribute('aria-labelledby','calendar-close-title');
  box.setAttribute('aria-describedby','calendar-close-description');
  const title=el('h3','저장하지 않은 변경이 있습니다.');title.id='calendar-close-title';
  const description=el('p','작성 중인 내용을 어떻게 할까요?');description.id='calendar-close-description';
  const resume=()=>{dismissCloseConfirm();if(focus?.isConnected)focus.focus({preventScroll:true})};
  const actions=el('div','','confirm-actions');
  const keepWriting=button('계속 작성',resume,'primary');keepWriting.autofocus=true;
  actions.append(keepWriting,button('내용 유지하고 닫기',()=>{
   calendarDrafts.set(draft.key,draft);calendarDraft=null;dismissCloseConfirm();panel.close();
  }),button('저장하지 않고 닫기',()=>{
   calendarDrafts.delete(draft.key);calendarDraft=null;dismissCloseConfirm();panel.close();
  },'danger'));
  box.append(title,description,actions);document.body.append(box);
  let backdropDown=false;
  const outside=e=>{const b=box.getBoundingClientRect();return e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom};
  box.addEventListener('pointerdown',e=>{backdropDown=e.target===box&&outside(e)});
  box.addEventListener('click',e=>{if(backdropDown&&e.target===box&&outside(e))resume();backdropDown=false});
  box.addEventListener('cancel',e=>{e.preventDefault();e.stopPropagation();resume()});
  panel.addEventListener('close',dismissCloseConfirm,{once:true});
  showCalendarDialog(box);keepWriting.focus({preventScroll:true});return;
 }
 calendarDraft=null;discardQueuedCalendarReads(q=>q.detailNavigation);calendarPanel?.close();
}
function field(form,label,name,value='',type='text',options=null){
 const line=el('label',label),input=el(options?'select':type==='textarea'?'textarea':'input');
 if(options){for(const opt of options){const [v,t]=Array.isArray(opt)?opt:[opt,opt];input.append(new Option(t,v))}if(value&&!Array.from(input.options).some(o=>o.value===String(value)))input.append(new Option(value,value));}
 else if(type!=='textarea')input.type=type;
 input.name=name;input.setAttribute('aria-label',label);
 if(type==='checkbox'){input.checked=!!value;line.className='check';line.prepend(input)}else{input.value=value??'';line.append(input)}
 form.append(line);return input;
}
function values(form){const out=Object.fromEntries(new FormData(form));for(const i of form.querySelectorAll('input[type=checkbox]'))out[i.name]=i.checked;for(const i of form.querySelectorAll('input[name=start],input[name=end]'))out[i.name]=i.value;return out}
function section(form,title){const d=el('details');d.append(el('summary',title));form.append(d);return d}
function feedback(form){const e=el('div','','panel-error');e.setAttribute('role','status');form.append(e);return e}
async function runButton(btn,error,fn){if(btn.disabled)return;btn.disabled=true;error.textContent='저장 중…';const form=btn.closest('form'),panel=btn.closest('dialog');if(panel)panel.dataset.busy='true';if(form)form.inert=true;try{await fn()}catch(e){error.textContent=e.message}finally{if(panel)delete panel.dataset.busy;if(form)form.inert=false;btn.disabled=false}}
function mutate(){return reloadCalendar(true)}
function selectScope(value){
 if(!calendarBoot)return;
 const member=!['my','team'].includes(value)?value:null;
 if(member&&(!calendarBoot.managed||!Object.hasOwn(calendarBoot.members,member)))return;
 if(typeof resetCalendarSearch==='function')resetCalendarSearch();
 if(!member)memberSearchText='';calendarBoot.member=member;calendarBoot.team=value==='team';calendarEpoch++;
 const search=document.querySelector('.member-search');
 if(search){search.querySelector('input').value=member?calendarBoot.members[member]:'';search.querySelector('.member-search-results').hidden=true;}
 latest={...latest,events:[],roster:{},scopeLabel:member?calendarBoot.members[member]:value==='team'?(calendarBoot.viewLabel||'지점 일정'):'내 일정'};
 if(calendarPanel)calendarPanel.close();calendarLoading=true;render(latest);reloadCalendar();
}
let memberSearchText='';
function memberSearchControl(){
 const wrap=el('div','','member-search'),input=el('input'),list=el('div','','member-search-results');
 wrap.dataset.key='member-search';wrap.searchContext=JSON.stringify([calendarBoot.uid,calendarBoot.access,calendarBoot.members]);
 input.type='search';input.placeholder='구성원 검색';input.setAttribute('aria-label','구성원 검색');input.value=memberSearchText||(calendarBoot.member?calendarBoot.members[calendarBoot.member]:'');
 list.setAttribute('role','group');list.setAttribute('aria-label','구성원 검색 결과');list.hidden=true;wrap.append(input,list);
 const draw=()=>{list.replaceChildren();const query=input.value.trim().toLocaleLowerCase();memberSearchText=input.value;
  for(const [uid,name] of Object.entries(calendarBoot.members).sort((a,b)=>a[1].localeCompare(b[1],'ko'))){
   if(query&&!name.toLocaleLowerCase().includes(query))continue;
   list.append(button(name,()=>{memberSearchText=name;list.hidden=true;selectScope(uid)},'',name+' 일정 보기'));
  }
  if(!list.children.length)list.append(el('p','검색 결과가 없습니다.','hint'));list.hidden=false;
 };
 input.oninput=draw;input.onfocus=draw;input.onkeydown=e=>{if(e.key==='Escape'){list.hidden=true;input.blur()}if(e.key==='Enter'){e.preventDefault();list.querySelector('button')?.click()}};
 wrap.addEventListener('focusout',()=>setTimeout(()=>{if(!wrap.contains(document.activeElement))list.hidden=true},0));
 return wrap;
}
async function openDetail(id){
 const card=latest.events.find(e=>e.id===id),body=createPanel('일정 상세',card?.readable!==false);const panel=calendarPanel;
 if(document.body.dataset.shellFirst==='true'&&card?.readable!==false)detailPlaceholder(body,card);
 else body.append(el('p',card?.label||'일정을 불러오는 중…'));
 if(card&&card.readable===false){discardQueuedCalendarReads(q=>q.detailNavigation);body.prepend(el('h2',card.short));body.append(el('p','이 일정은 공개된 요약 정보만 조회할 수 있습니다.'));return}
 try{panel.setAttribute('aria-busy','true');const data=await rpc('detail',{id,lazy_contracts:true},{detailNavigation:true});if(calendarPanel!==panel)return;showDetail(data,body)}catch(e){if(calendarPanel===panel){body.querySelector('[role=status]')?.remove();body.append(el('p',e.message,'panel-error'),button('다시 불러오기',()=>openDetail(id)))}}finally{panel.removeAttribute('aria-busy')}
}
function detailPlaceholder(body,card){
 body.append(el('h2',card?.short||'일정 상세'));
 for(const [label,value] of [['날짜',card?.day],['시간',card?.timePending?'시간 미정':card?.start?.slice(0,5)||''],['활동 종류',card?.kind],['상태',card?.status],['장소',card?.place],['메모',''],['활동 결과',''],['피드백','']]){
  const line=el('div','','detail-line');line.append(el('strong',label));
  if(value)line.append(document.createTextNode(value));
  else {const placeholder=el('span','','calendar-placeholder');placeholder.setAttribute('aria-hidden','true');line.append(placeholder)}
  body.append(line);
 }
 const status=el('p','상세 내용을 불러오고 있습니다.','hint');status.setAttribute('role','status');body.append(status);
}
function showDetail(data,body){
 const row=data.row;body.replaceChildren();if(dayListReturn)body.append(button('‹ 목록으로',()=>openDayList(dayListReturn)));body.append(el('h2',row.title));
 for(const [label,value] of [['날짜',row.day],['시간',row.start_time?row.start_time.slice(0,5)+(row.end_time?'–'+row.end_time.slice(0,5):''):row.time_pending?'시간 미정':'종일'],['활동 종류',row.kind],['상태',row.kind==='휴무'?'':row.status],['장소',row.place],['동행자',calendarBoot.people[row.companion]],['메모',row.note],['활동 결과',row.result],['지원 요청',row.help]]){if(value){const line=el('div','','detail-line');line.append(el('strong',label),document.createTextNode(value));body.append(line)}}
 if(row.owner===calendarBoot.uid){
  const resultButton=button('완료 · 결과 처리',()=>openResult(row),'result-trigger');resultButton.hidden=row.kind==='휴무';calendarPanel.querySelector('.panel-head').insertBefore(resultButton,calendarPanel.querySelector('.panel-head button'));
  const actions=el('div','','panel-actions');actions.append(button('일정 수정',()=>openEditor(row,'edit')),button('일정 복사',()=>openEditor(row,'copy')),button('일정 삭제',()=>deleteEvent(row),'danger'));body.append(actions);
  const next=section(body,'다음 활동 추가');next.hidden=row.kind==='휴무';next.append(button('후속 일정 작성',()=>openEditor(row,'follow')));
  const contracts=section(body,'청약·계약 입력 및 수정');contracts.hidden=row.kind==='휴무';
  const content=el('div');contracts.append(content);let loaded=false,loading=false;
  const draw=items=>{content.replaceChildren(button('새 청약',()=>openContract(row,null)));for(const c of items)content.append(button(c.insurer+' · '+Number(c.amount).toLocaleString()+'원 · '+c.status,()=>openContract(row,c),'row'));loaded=true;};
  const load=async()=>{if(loaded||loading||!contracts.open)return;loading=true;content.replaceChildren(el('p','청약을 불러오는 중…','hint'));try{draw(await rpc('detail_contracts',{id:row.id}))}catch(e){content.replaceChildren(el('p',e.message,'panel-error'),button('다시 불러오기',load))}finally{loading=false}};
  if(Array.isArray(data.contracts))draw(data.contracts);contracts.addEventListener('toggle',load);
 }
 const reviews=section(body,'피드백');reviews.open=true;paintReviews(reviews,data);
}
function openResult(row){
 const parentPanel=calendarPanel,box=el('dialog','','calendar-result-overlay');box.setAttribute('aria-label','완료 · 결과 처리');
 const close=()=>{if(!box.dataset.busy)box.close()};
 const head=el('div','','panel-head');head.append(el('h3','완료 · 결과 처리'),button('×',close,'','결과 처리 닫기'));box.append(head);
 const form=el('form');box.append(form);
 const status=field(form,'처리 결과','status','완료','text',['완료','연기','취소']);
 field(form,'활동 결과 · 선택','result',row.result||'','textarea');
 const next=el('div','','result-follow');form.append(next);
 const follow=field(next,'새 일정 날짜','follow',iso(add(date(row.day>latest.today?row.day:latest.today),1)),'date');follow.min=row.day;
 field(next,'새 일정 시작 시간','follow_start',row.start_time?.slice(0,5)||'','time');field(next,'새 일정 종료 시간 · 선택','follow_end',row.end_time?.slice(0,5)||'','time');
 const paint=()=>{next.hidden=status.value!=='연기';follow.required=status.value==='연기';status.dataset.status=status.value};status.onchange=paint;paint();
 const error=feedback(form),save=button('결과 저장',()=>{if(!form.reportValidity())return;runButton(save,error,async()=>{
  const v=values(form),data={day:row.day,title:row.title,kind:row.kind,mode:row.start_time?'시간 지정':row.time_pending?'시간 미정':'종일',start:row.start_time||'',end:row.end_time||'',place:row.place||'',note:row.note||'',support:!!row.help,help:row.help||'',help_recipient:row.help_recipient||'',companion:row.companion,common:row.common,status:v.status,result:v.result,follow:v.status==='연기'?v.follow:''};
  if(v.status==='연기')Object.assign(data,{follow_start:v.follow_start,follow_end:v.follow_end});
  const result=await rpc('save',{id:row.id,revision:row.revision,data});box.close();openDetail(row.id);mutate();calendarStatus(result.updated_count>1?'반복 일정 '+result.updated_count+'건을 저장했습니다.':'저장했습니다.');
 })},'primary');form.append(save,button('닫기',close));form.onsubmit=e=>{e.preventDefault();save.click()};
 box.addEventListener('cancel',e=>{e.preventDefault();e.stopPropagation();close()});box.addEventListener('close',()=>{box.remove();parentPanel?.querySelector('.result-trigger')?.focus({preventScroll:true})});
 parentPanel.addEventListener('close',()=>box.close(),{once:true});document.body.append(box);showCalendarDialog(box);
}
function paintReviews(host,data){
 host.replaceChildren(el('summary','피드백'));const row=data.row,panel=calendarPanel;
 const refresh=async()=>{const fresh=await rpc('detail',{id:row.id,lazy_contracts:true});if(panel===calendarPanel)paintReviews(host,fresh)};
 for(const r of data.reviews){
  const card=el('div','','feedback-card');card.append(el('small',(r.author||'관리자')+' · '+new Date(r.created_at).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})+(r.updated_at?' · 수정됨':'')),el('p',r.message));host.append(card);
  if(r.reviewer===calendarBoot.uid){
   const actions=el('div','','panel-actions');card.append(actions);
   actions.append(button('수정',()=>{actions.replaceChildren();const f=el('form');actions.append(f);const input=field(f,'피드백 수정','message',r.message,'textarea');input.maxLength=4000;const error=feedback(f),save=button('수정 저장',()=>runButton(save,error,async()=>{await rpc('review_edit',{id:row.id,review:r.id,version:r.edit_version,message:input.value});await refresh()}));f.append(save,button('취소',()=>paintReviews(host,data)));f.onsubmit=e=>e.preventDefault();input.focus()}));
   actions.append(button('삭제',()=>{const confirmBox=el('dialog','','calendar-close-confirm');confirmBox.setAttribute('aria-label','피드백 삭제 확인');confirmBox.append(el('h3','이 피드백을 삭제할까요?'));const error=feedback(confirmBox),remove=button('피드백 삭제',()=>runButton(remove,error,async()=>{await rpc('review_delete',{id:row.id,review:r.id,version:r.edit_version});await refresh();confirmBox.close()}),'danger');confirmBox.append(remove,button('취소',()=>confirmBox.close()));confirmBox.addEventListener('close',()=>retireDialog(confirmBox));document.body.append(confirmBox);showCalendarDialog(confirmBox)}));
  }
 }
 if(!data.reviews.length)host.append(el('p','등록된 피드백이 없습니다.','hint'));
 if(data.canReview){const f=el('form');host.append(f);const input=field(f,'피드백','message','','textarea');input.maxLength=4000;const seed=crypto.randomUUID(),error=feedback(f),save=button('피드백 등록',()=>runButton(save,error,async()=>{await rpc('review',{id:row.id,revision:row.revision,message:input.value,seed});await refresh()}),'primary');f.append(save);f.onsubmit=e=>e.preventDefault();}
}
function formatClockInput(input,event){
 const raw=input.value,pos=input.selectionStart??raw.length;
 let digits=raw.replace(/\D/g,'').slice(0,4),before=raw.slice(0,pos).replace(/\D/g,'').length;
 // Backspace over the generated separator deletes the preceding digit.
 if(event.inputType==='deleteContentBackward'&&digits.length===2&&!raw.includes(':')){digits=digits.slice(0,1);before=1}
 input.value=digits.length>=2?digits.slice(0,2)+':'+digits.slice(2):digits;
 const caret=Math.min(input.value.length,before+(before>=2?1:0));input.setSelectionRange(caret,caret);
}
function normalizeClock(value){
 let s=value.trim();if(!s)return '';
 if(/^\d{2}:\d?$/.test(s))s=s.replace(':','');
 if(/^\d{1,2}$/.test(s))s=s.padStart(2,'0')+':00';else if(/^\d{3,4}$/.test(s)){s=s.padStart(4,'0');s=s.slice(0,2)+':'+s.slice(2)}
 if(!/^\d{1,2}:\d{2}$/.test(s))return null;
 const [h,m]=s.split(':').map(Number);return h<24&&m<60?String(h).padStart(2,'0')+':'+String(m).padStart(2,'0'):null;
}
let calendarDrag=null,calendarMoving=false;
function markMovedCalendarRanges(original,day){
 // Keep versioned data for incremental revalidation, but never paint an old move.
 for(const [key,cached] of calendarCache){
  if([original,day].some(d=>d>=cached.rangeStart&&d<=cached.rangeEnd))calendarCache.set(key,{...cached,movePending:true});
 }
 if(calendarMemory)calendarMemory.cache=new Map(calendarCache);
}
async function moveCalendarEvent(item,day){
 if(calendarMoving||item.member!==calendarBoot.uid||item.day===day)return;
 calendarMoving=true;calendarEpoch++;const original=item.day;markMovedCalendarRanges(original,day);
 latest={...latest,events:latest.events.map(e=>e.id===item.id?{...e,day}:e)};render(latest);
 try{
  const result=await rpc('move',{id:item.id,revision:item.revision,day});
  await reloadCalendar(true);const notice=document.getElementById('move-notice');notice.replaceChildren(document.createTextNode(day+'로 이동했습니다. '));notice.hidden=false;
  const undo=button('되돌리기',async()=>{if(calendarMoving)return;calendarMoving=true;calendarEpoch++;markMovedCalendarRanges(original,day);undo.disabled=true;try{await rpc('move',{id:item.id,revision:result.revision,day:original});notice.hidden=true;await reloadCalendar(true)}catch(e){notice.replaceChildren(document.createTextNode(e.message));await reloadCalendar(true)}finally{calendarMoving=false}});notice.append(undo);
 }catch(e){latest={...latest,events:latest.events.map(e=>e.id===item.id?item:e)};render(latest);await reloadCalendar(true);const notice=document.getElementById('move-notice');notice.textContent=e.message;notice.hidden=false;}
 finally{calendarMoving=false}
}
function wireCalendarDrag(chip,item){
 if(item.groupLeave)return;
 if(item.member!==calendarBoot?.uid)return;
 chip.draggable=true;chip.classList.add('draggable-event');
 chip.ondragstart=e=>{if(!matchMedia('(min-width:701px) and (pointer:fine)').matches||calendarMoving||calendarPanel){e.preventDefault();return}calendarDrag={...item};e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',item.id)};
 chip.ondragend=()=>{calendarDrag=null;suppressClickUntil=Date.now()+450;document.querySelectorAll('.drop-target').forEach(e=>e.classList.remove('drop-target'))};
}
function wireCalendarDrop(box,day){
 box.ondragover=e=>{if(calendarDrag&&calendarDrag.day!==day){e.preventDefault();e.dataTransfer.dropEffect='move';e.currentTarget.classList.add('drop-target')}};
 box.ondragleave=e=>e.currentTarget.classList.remove('drop-target');
 box.ondrop=e=>{e.preventDefault();e.currentTarget.classList.remove('drop-target');const item=calendarDrag;calendarDrag=null;suppressClickUntil=Date.now()+450;if(item)moveCalendarEvent(item,day)};
}
async function openEmptyDay(targetDay,returnDay){
 const body=createPanel('일정 없음'),panel=calendarPanel,form=el('form');body.append(form);form.onsubmit=e=>e.preventDefault();
 const status=el('p',targetDay+' 등록 상태를 확인하는 중…','hint'),error=feedback(form),actions=el('div','','editor-actions');
 form.prepend(status);form.append(actions);
 const owner=calendarBoot.uid,access=calendarBoot.access;
 const current=()=>panel===calendarPanel&&panel.open&&owner===calendarBoot.uid&&access===calendarBoot.access;
 const paint=state=>{
  if(!current())return;
  status.textContent=state.day+' · '+(state.confirmed?'일정 없음으로 등록되어 있습니다.':state.has_events?'선택한 날짜에 개인 일정 또는 휴무가 등록되어 있습니다.':'아직 일정 없음으로 등록하지 않았습니다.');
  actions.replaceChildren();
  const back=button('일정 입력으로 돌아가기',()=>openEditor(null,'new',returnDay));
  const save=button(state.confirmed?'일정 없음 등록 취소':'일정 없음 등록',()=>runButton(save,error,async()=>{
   const result=await rpc('save_empty_day',{day:state.day,confirmed:!state.confirmed});
   if(!current())return;
   paint(result);error.textContent=result.confirmed?'등록했습니다. 같은 날짜에 일정이나 휴무를 추가하면 자동 해제됩니다.':'등록을 취소했습니다.';
  }),'primary');
  save.disabled=!state.confirmed&&state.has_events;actions.append(back,save);
 };
 const load=async()=>{error.textContent='';actions.replaceChildren();try{const state=await rpc('empty_day',{day:targetDay});paint(state)}catch(e){if(!current())return;status.textContent='등록 상태를 확인하지 못했습니다.';error.textContent=e.message;actions.append(button('다시 확인',load),button('일정 입력으로 돌아가기',()=>openEditor(null,'new',returnDay)))}};
 await load();
}
function openSeriesScope(panel,{label,description,choices,confirmLabel,destructive=false,submit,returnFocus}){
 if(!panel?.open||panel.seriesScopeDialog)return;
 const box=panel.seriesScopeDialog=el('dialog','','calendar-close-confirm');
 box.setAttribute('aria-label',label);
 const form=el('form'),options=el('fieldset'),legend=el('legend','적용 범위');
 form.append(el('h3',label),el('p',description),options);options.append(legend);
 for(const [scope,title] of choices){
  const line=el('label','','check'),input=el('input');
  input.type='radio';input.name='series_scope';input.value=scope;
  line.append(input,document.createTextNode(title));options.append(line);
 }
 const error=feedback(form),actions=el('div','','confirm-actions');
 const back=button('돌아가기',()=>{if(!box.dataset.busy)box.close()});back.autofocus=true;
 const save=button(confirmLabel,()=>{
  const scope=form.elements.series_scope.value;
  if(!scope||!panel.open)return;
  runButton(save,error,()=>submit(scope,error,()=>box.close()));
 },destructive?'danger':'primary');save.disabled=true;
 options.addEventListener('change',()=>{save.disabled=!form.elements.series_scope.value;error.textContent=''});
 form.onsubmit=e=>{e.preventDefault();save.click()};
 actions.append(back,save);form.append(actions);box.append(form);
 const onParentClose=()=>{if(box.open)box.close()};
 panel.addEventListener('close',onParentClose,{once:true});
 box.addEventListener('cancel',e=>{e.preventDefault();e.stopPropagation();if(!box.dataset.busy)box.close()});
 box.addEventListener('close',()=>{
  delete panel.seriesScopeDialog;panel.removeEventListener('close',onParentClose);
  retireDialog(box);if(panel.open&&returnFocus?.isConnected)returnFocus.focus({preventScroll:true});
 },{once:true});
 document.body.append(box);showCalendarDialog(box);back.focus({preventScroll:true});
}
let recipientFlight=null;
async function openEditor(row,kind,day){
 const editing=['edit','result'].includes(kind),key=kind+':'+(row?.id||day),saved=calendarDrafts.get(key);
 const body=createPanel({edit:'일정 수정',result:'완료 · 결과 처리',copy:'일정 복사',follow:'다음 활동 추가',new:'일정 등록'}[kind],true);
 let initial={day:day||row?.day||selected,title:row?.title||'',kind:kind==='follow'?({TA:'AP',AP:'PC'}[row.kind]||'미분류'):row?.kind||'미분류',mode:row?.start_time?'시간 지정':row?.time_pending||!row?'시간 미정':'종일',start:row?.start_time?.slice(0,5)||'',end:row?.end_time?.slice(0,5)||'',place:row?.place||'',note:row?.note||'',support:editing&&!!row.help,help:editing?row.help||'':'',help_recipient:editing?row.help_recipient||'':'',companion:row?.companion||'',common:editing&&row.common,status:editing?row.status:'예정',result:editing?row.result||'':'',repeat:false,repeats:1,follow:''};
 if(kind==='follow')initial={...initial,mode:'시간 미정',start:'',end:'',place:'',note:'',companion:''};
 if(kind==='result')initial.status='완료';
 const draft=calendarDraft=saved||{key,seed:crypto.randomUUID(),values:initial,dirty:false,row:row?{...row}:null,manualKind:false};calendarDrafts.set(key,draft);row=draft.row;
 const v=draft.values,form=el('form');body.append(form);
 let status,paintLeave=()=>{};
 if(kind!=='result'){
  const title=field(form,'일정명','title',v.title);title.required=true;title.maxLength=200;
  const pair=el('div','','pair');form.append(pair);field(pair,'날짜','day',v.day,'date').required=true;const activity=field(pair,'활동 종류','kind',v.kind,'text',[...new Set([...calendarBoot.kinds,...(editing&&v.kind?[v.kind]:[])])]);
  const opts=el('div','','pair');form.append(opts);
  const allDay=field(opts,'종일','all_day',v.all_day??v.mode==='종일','checkbox'),times=el('div','','pair');if(calendarBoot.managed)field(opts,'지점 공통 일정','common',v.common,'checkbox');form.append(times);
  times.style.alignItems='start';
  const start=field(times,'시작 시간','start',v.start),endWrap=el('div');times.append(endWrap);const end=field(endWrap,'종료 시간 · 선택','end',v.end);
  const endError=el('p','','panel-error time-range-error');endError.setAttribute('aria-live','polite');endWrap.append(endError);
  const hint=el('p','','hint');form.append(hint);
  const mode=field(form,'시간 저장 방식','mode',v.mode,'hidden');mode.parentElement.hidden=true;
  const auto=field(form,'시간 자동 판별','auto_time','1','hidden');auto.parentElement.hidden=true;
  const updateTime=()=>{times.hidden=allDay.checked;start.disabled=end.disabled=allDay.checked;mode.value=allDay.checked?'종일':start.value.trim()?'시간 지정':'시간 미정';const t=normalizeClock(start.value);hint.textContent=allDay.checked?'종일 일정':t===null?'0~23시, 0~59분으로 입력해 주세요.':t? t+' · '+(Number(t.slice(0,2))<12?'오전 ':'오후 ')+(Number(t.slice(0,2))%12||12)+'시 '+Number(t.slice(3))+'분':'비워두면 시간 미지정으로 저장됩니다.'};
  const validateEnd=()=>{const a=normalizeClock(start.value),b=normalizeClock(end.value);const msg=allDay.checked?'':end.value.trim()&&!start.value.trim()?'시작 시간을 먼저 입력해 주세요.':a&&b&&b<=a?'종료 시간은 시작 시간보다 늦어야 합니다.':'';end.setCustomValidity(msg);endError.textContent=msg};
  for(const input of [start,end]){input.inputMode='numeric';input.placeholder='--:--';input.maxLength=5;input.oninput=e=>{formatClockInput(input,e);input.setCustomValidity('');updateTime();validateEnd()};input.onblur=()=>{const t=normalizeClock(input.value);input.setCustomValidity(t===null?'시간을 확인해 주세요. 예: 930 또는 1430':'');if(t!==null)input.value=t;updateTime();if(t!==null)validateEnd();input.dispatchEvent(new Event('change',{bubbles:true}))};}
  allDay.onchange=()=>{updateTime();validateEnd()};updateTime();validateEnd();
  if(kind==='new'){
   const suggestion=el('button','','hint');suggestion.type='button';title.parentElement.after(suggestion);
   const candidate=()=>!allDay.checked&&!start.value&&!end.value&&activity.value!=='휴무'&&/^([01]\d|2[0-3])([0-5]\d)[ \t]+([^\s~～∼–—-].*)$/.exec(title.value.trim());
   const refresh=()=>{const m=candidate();suggestion.hidden=!m;if(m)suggestion.textContent=m[1]+':'+m[2]+' 적용'};
   suggestion.onclick=()=>{const m=candidate();if(!m)return;start.value=m[1]+':'+m[2];title.value=m[3];updateTime();validateEnd();title.dispatchEvent(new Event('input',{bubbles:true}));refresh()};
   form.addEventListener('input',refresh);form.addEventListener('change',refresh);refresh();
  }
  const place=field(form,'장소 · 선택','place',v.place);
  const extra=section(form,'추가 정보 · 선택');extra.open=!!(v.note||v.companion||v.support||v.repeat||v.common);field(extra,'메모','note',v.note,'textarea');field(extra,'동행자','companion',v.companion,'text',[['','선택 안 함'],...Object.entries(calendarBoot.people).filter(([u])=>u!==calendarBoot.uid)]);
  title.autofocus=true;title.focus({preventScroll:true});
  const support=field(extra,'지원 요청','support',v.support,'checkbox'),help=field(extra,'지원받을 내용','help',v.help);const managers=Object.entries(calendarBoot.supportRecipients||{});
  const recipient=field(extra,'지원 요청 대상','help_recipient',v.help_recipient||(managers.length===1?managers[0][0]:''),'text',[['','관리자를 선택하세요'],...managers]);
  const supportHint=el('p','','hint');extra.append(supportHint);let recipientsLoading=false;
  const loadRecipients=async()=>{
   if(recipientsLoading||!support.checked)return;
   recipientsLoading=true;recipient.disabled=true;supportHint.textContent='지원 요청 대상을 불러오는 중…';
   const owner=calendarBoot.uid,access=calendarBoot.access;
   try{
    if(!calendarBoot.supportRecipients){recipientFlight??=rpc('support_recipients');const found=await recipientFlight;if(owner!==calendarBoot.uid||access!==calendarBoot.access)return;calendarBoot.supportRecipients=found;}
    const items=Object.entries(calendarBoot.supportRecipients);const chosen=recipient.value;
    recipient.replaceChildren(new Option('관리자를 선택하세요',''),...items.map(([id,label])=>new Option(label,id)));
    recipient.value=items.some(([id])=>id===chosen)?chosen:items.length===1?items[0][0]:'';
    supportHint.textContent=items.length?'':'연결된 요청 대상이 없습니다. 담당 관리자 연결을 확인해 주세요.';
   }catch(e){supportHint.replaceChildren(document.createTextNode(e.message),button('다시 확인',loadRecipients));}
   finally{recipientsLoading=false;recipientFlight=null;recipient.disabled=false;}
  };
  const supportVisibility=()=>{help.parentElement.hidden=!support.checked;recipient.parentElement.hidden=!support.checked;supportHint.hidden=!support.checked;if(support.checked)loadRecipients()};supportVisibility();support.onchange=supportVisibility;
  if(!editing){const repeat=field(extra,'매주 반복','repeat',v.repeat,'checkbox'),count=field(extra,'총 등록 횟수 · 이번 일정 포함','repeats',v.repeats,'number');count.min=1;count.max=52;count.parentElement.hidden=!repeat.checked;repeat.onchange=()=>count.parentElement.hidden=!repeat.checked;}
  
  title.addEventListener('input',()=>{if(!editing&&kind!=='copy'&&kind!=='follow'&&!draft.manualKind){const found=[...new Set((title.value.toUpperCase().match(/\b(TA|AP|PC|CS)\b/g)||[]))];activity.value=found.length===1?found[0]:'미분류'}});
  const choice=el('div','','switch leave-switch');form.prepend(choice);
  const ordinary=button('일정',()=>{activity.value='미분류';if(title.value==='휴무')title.value='';paintLeave();form.dispatchEvent(new Event('change',{bubbles:true}))});
  const leave=button('휴무',()=>{activity.value='휴무';paintLeave();form.dispatchEvent(new Event('change',{bubbles:true}))});choice.append(ordinary,leave);
  if(kind==='new')choice.append(button('일정 없음',()=>openEmptyDay(form.elements.day.value,day)));
  const leaveOptions=el('div','','leave-options');pair.after(leaveOptions);
  const multi=field(leaveOptions,'여러 날','leave_multiple',!!v.leave_multiple,'checkbox');multi.parentElement.hidden=editing;
  const until=field(leaveOptions,'종료일','leave_end',v.leave_end||v.day,'date');until.min=v.day;
  const warning=el('p','','hint');leaveOptions.append(warning);
  paintLeave=()=>{
   const off=activity.value==='휴무';if(off)draft.manualKind=true;
   ordinary.classList.toggle('active',!off);leave.classList.toggle('active',off);
   title.parentElement.hidden=off;activity.parentElement.hidden=off;allDay.parentElement.hidden=off;place.parentElement.hidden=off;extra.hidden=off;leaveOptions.hidden=!off;
   until.parentElement.hidden=!multi.checked||editing;until.disabled=!off||!multi.checked||editing;
   if(off){title.value='휴무';allDay.checked=true;support.checked=false;help.value='';recipient.value='';}
   updateTime();hint.hidden=off;
   form.querySelectorAll('.status-section').forEach(x=>x.hidden=off);
   const count=(latest.events||[]).filter(e=>e.member===calendarBoot.uid&&e.kind!=='휴무'&&e.day>=form.elements.day.value&&e.day<=(multi.checked?until.value:form.elements.day.value)).length;
   warning.textContent=count?'현재 불러온 기간에 기존 일정 '+count+'건이 있습니다. 기존 일정은 유지됩니다.':'';
   const save=form.querySelector('.editor-actions .primary');if(save)save.textContent=off?(editing?'휴무 변경 저장':'휴무 등록'):(editing?'변경 저장':'일정 등록');
  };
  activity.onchange=()=>{draft.manualKind=true;paintLeave()};multi.onchange=paintLeave;until.onchange=paintLeave;
  form.elements.day.addEventListener('change',()=>{until.min=form.elements.day.value;if(until.value<until.min)until.value=until.min;paintLeave()});

 }
 if(editing){const state=kind==='result'?form:section(form,'처리 상태 · 활동 결과');state.classList.add('status-section');if(state.tagName==='DETAILS')state.open=v.status!=='예정';status=field(state,kind==='result'?'처리 결과':'처리 상태','status',v.status,'text',kind==='result'?['완료','연기','취소']:['예정','완료','연기','취소']);status.dataset.status=status.value;status.addEventListener('change',()=>status.dataset.status=status.value);field(state,'활동 결과 · 선택','result',v.result,'textarea');const follow=field(state,kind==='result'?'새 일정 날짜':'후속 일정 날짜 · 선택','follow',v.follow,'date');follow.min=v.day;field(state,'새 일정 시작 시간','follow_start',v.follow_start??row.start_time?.slice(0,5)??'','time');field(state,'새 일정 종료 시간 · 선택','follow_end',v.follow_end??row.end_time?.slice(0,5)??'','time');if(kind==='result'){follow.parentElement.hidden=status.value!=='연기';status.onchange=()=>{follow.parentElement.hidden=status.value!=='연기';if(status.value==='연기'&&!follow.value)follow.value=iso(add(date(row.day>latest.today?row.day:latest.today),1))}}}
 const error=feedback(form);
 const persist=async(scope,errorBox,dismiss=()=>{})=>{
  if(form.elements.support?.checked&&!calendarBoot.supportRecipients){errorBox.textContent='지원 요청 대상 조회를 완료한 뒤 저장해 주세요.';return}
  draft.values={...v,...values(form)};if(draft.values.kind==='휴무'&&!draft.values.leave_multiple)draft.values.leave_end='';if(kind==='result'&&draft.values.status!=='연기')draft.values.follow='';
  const result=await rpc('save',{id:editing?row.id:null,revision:editing?row.revision:null,parent:kind==='follow'?row.id:null,seed:draft.seed,data:draft.values,scope,overlap:draft.overlapScope===scope?draft.overlap:undefined});
  if(result.overlap){draft.overlap=result.overlap;draft.overlapScope=scope;errorBox.textContent=result.message;return}
  dismiss();draft.dirty=false;calendarDrafts.delete(key);if(calendarDraft===draft){calendarDraft=null;latest={...latest,day:result.day};selected=result.day;context=null;openDetail(result.id)}mutate();calendarStatus(result.updated_count>1?'반복 일정 '+result.updated_count+'건을 저장했습니다.':'저장했습니다.');
 };
 const save=button(editing?'변경 저장':'일정 등록',()=>{
  for(const input of form.querySelectorAll('input[name=start],input[name=end]'))input.dispatchEvent(new Event('blur'));
  if(!form.reportValidity())return;
  if(kind==='edit'&&row.series_id&&row.kind!=='휴무'&&form.elements.kind.value!=='휴무'){
   openSeriesScope(calendarPanel,{label:'반복 일정 수정',description:'어디까지 변경할까요? 이후 회차는 예정 상태인 일정의 변경 항목만 반영됩니다.',choices:[['one','이번 일정만'],['future','이번 일정 및 이후 반복 일정']],confirmLabel:'변경 적용',submit:persist,returnFocus:save});
  }else runButton(save,error,()=>persist(undefined,error));
 },'primary');const actions=el('div','','editor-actions');actions.append(button('닫기',()=>closePanel()),save);form.append(actions);
 if(editing){form.append(button('최신 기록 불러오기',()=>{if(confirm('현재 입력 대신 최신 저장 내용을 불러올까요?')){calendarDrafts.delete(key);if(calendarDraft===draft){calendarDraft=null;openDetail(row.id)}}}));}
 paintLeave();
 const remember=()=>{draft.values={...v,...values(form)};draft.dirty=true};form.addEventListener('input',remember);form.addEventListener('change',remember);form.onsubmit=e=>{e.preventDefault();save.click()};
}
function deleteEvent(row){
 let panel=calendarPanel;const returnFocus=document.activeElement;
 const warning='일정은 즉시 삭제되며 복구할 수 없습니다. 연결된 계약·후속 활동은 보존됩니다.';
 const remove=async(scope,error,dismiss=()=>{})=>{
  await rpc('delete',{id:row.id,revision:row.revision,future:scope==='future'});
  for(const [k,d] of calendarDrafts)if(d.row?.id===row.id)calendarDrafts.delete(k);
  dismiss();if(calendarPanel===panel)calendarPanel?.close();mutate();
 };
 if(row.series_id){
  openSeriesScope(panel,{label:'반복 일정 삭제',description:row.day+' · '+row.title+' / '+warning,choices:[['one','이번 일정만'],['future','이번 일정 및 이후 반복 일정']],confirmLabel:'일정 삭제 확인',destructive:true,submit:remove,returnFocus});
  return;
 }
 const body=createPanel('일정 삭제');panel=calendarPanel;body.append(el('p',row.day+' · '+row.title),el('p',warning));
 const f=el('form');body.append(f);const error=feedback(f),save=button('일정 삭제 확인',()=>runButton(save,error,()=>remove('one',error)),'danger');f.append(save);f.onsubmit=e=>e.preventDefault();
}
function openContract(row,old){
 const key='contract:'+(old?.id||row.id),saved=calendarDrafts.get(key),body=createPanel('청약·계약 입력 및 수정',true),f=el('form');body.append(f);
 const draft=calendarDraft=saved||{key,seed:crypto.randomUUID(),dirty:false,values:old||{},row:old};calendarDrafts.set(key,draft);old=draft.row;const v=draft.values;
 field(f,'보험사','insurer',v.insurer||calendarBoot.insurers[0],'text',calendarBoot.insurers);field(f,'보험 구분','category',v.category||'인보험','text',['인보험','일반보험','자동차보험']);field(f,'납입 방식','payment',v.payment||'월납','text',['월납','연납','일시납']);const amount=field(f,'보험료 · 원','amount',v.amount||0,'number');amount.min=1;amount.required=true;
 field(f,'접수일','day',v.day||row.day,'date').required=true;const status=field(f,'청약 상태','status',v.status||'청약 접수','text',['청약 접수','심사 중','성립','철회','미성립']);const effective=field(f,'성립일','effective',v.effective||v.day||row.day,'date');effective.parentElement.hidden=status.value!=='성립';status.onchange=()=>effective.parentElement.hidden=status.value!=='성립';field(f,'상품명 · 선택','product',v.product||'');field(f,'계약 메모 · 선택','note',v.note||'','textarea');
 const error=feedback(f),save=button('청약 저장',()=>{if(!f.reportValidity())return;runButton(save,error,async()=>{draft.values=values(f);await rpc('contract',{event:row.id,id:old?.id,revision:old?.revision,seed:draft.seed,data:draft.values});calendarDrafts.delete(key);if(calendarDraft===draft){calendarDraft=null;openDetail(row.id)}})},'primary');f.append(save);const remember=()=>{draft.values=values(f);draft.dirty=true};f.addEventListener('input',remember);f.addEventListener('change',remember);f.onsubmit=e=>{e.preventDefault();save.click()};
}
// Preserve browser-side drafts when the host is busy. Never intercept auth/logout.
addEventListener('beforeunload',e=>{if(calendarDraft?.dirty){e.preventDefault();e.returnValue=''}});

// Date lists share the existing dialog; editor state is never rebuilt by updates.
let dayListReturn=null,dayListUndo=null,dayListMode='time';
function dayListOwner(item){
 return item.common?'지점 공통':item.ownerName||latest.roster?.[item.member]||calendarBoot.members?.[item.member]||'구성원';
}
function dayListGroups(items){
 const groups=new Map();
 for(const item of items){
  const key=item.common?'common':item.member;
  if(!groups.has(key))groups.set(key,{name:dayListOwner(item),items:[]});
  groups.get(key).items.push(item);
 }
 return [...groups.entries()].sort(([a,left],[b,right])=>Number(b==='common')-Number(a==='common')||left.name.localeCompare(right.name,'ko')||String(a).localeCompare(String(b)))
  .map(([key,group])=>({key,...group}));
}
function openDayList(day){
 if(!calendarBoot)return;
 dayListReturn=day;dayListUndo=null;
 if(day<latest.rangeStart||day>latest.rangeEnd){latest={...latest,day};selected=day;context=null;reloadCalendar()}
 const title=Number(day.slice(5,7))+'월 '+Number(day.slice(8))+'일 '+'일월화수목금토'[date(day).getUTCDay()]+'요일';
 const body=createPanel(title,true);calendarPanel.dataset.dayList=day;paintDayList();
}
function paintDayList(){
 const panel=calendarPanel,day=panel?.dataset.dayList;
 if(!day||panel.dataset.busy)return;
 const body=panel.querySelector('.panel-content'),scroll=body.querySelector('.day-list-scroll')?.scrollTop||0;
 const items=latest.events.filter(e=>e.day===day&&(prefs.showCompleted||!e.done||e.id===calendarSearchFocus?.id)).sort((a,b)=>(b.kind==='휴무')-(a.kind==='휴무')||Number(!!a.timePending)-Number(!!b.timePending)||(a.start||'').localeCompare(b.start||'')||a.id.localeCompare(b.id));
 const canGroup=!!calendarBoot.managed&&!!calendarBoot.team&&!calendarBoot.member,grouped=canGroup&&dayListMode==='member';
 const fresh=el('div'),list=el('div','','day-list-scroll');if(calendarSearchFocus&&calendarSearch){fresh.append(button('‹ 검색 결과로',openCalendarSearch));if(!prefs.showCompleted||!prefs.showWeekends)fresh.append(el('p','검색한 일정은 숨김 설정과 관계없이 표시됩니다.','hint'));}
 fresh.append(el('p',(latest.scopeLabel||'내 일정')+(calendarLoading?' · 조회 중':' · '+items.length+'건'),'hint'));
 const nav=el('div','','day-list-nav');nav.append(button('‹ 이전 날짜',()=>openDayList(iso(add(date(day),-1)))),button('오늘',()=>openDayList(latest.today)),button('다음 날짜 ›',()=>openDayList(iso(add(date(day),1)))));fresh.append(nav);
 const head=panel.querySelector('.panel-head'),oldModes=head.querySelector('.day-list-modes');
 if(canGroup){
  const makeModes=placement=>{
   const modes=el('div','','day-list-modes '+placement);modes.setAttribute('role','group');modes.setAttribute('aria-label','일정 정렬 방식');
   for(const [value,label] of [['time','시간순'],['member','구성원별']]){
    const toggle=button(label,()=>{if(dayListMode===value)return;dayListMode=value;const current=body.querySelector('.day-list-scroll');if(current)current.scrollTop=0;paintDayList()});
    toggle.setAttribute('aria-pressed',String(dayListMode===value));modes.append(toggle);
   }
   return modes;
  };
  const headerModes=makeModes('day-list-modes-desktop');
  if(oldModes)syncNode(oldModes,headerModes);else head.insertBefore(headerModes,head.lastElementChild);
  fresh.append(makeModes('day-list-modes-mobile'));
 }else oldModes?.remove();
 if(calendarLoading){const loading=el('p','일정을 불러오는 중입니다.','hint');loading.setAttribute('role','status');list.append(loading)}
 if(calendarLoadError)list.append(button('다시 불러오기',()=>reloadCalendar(true)));
 if(!items.length&&!calendarLoading&&!calendarLoadError)list.append(el('p','등록된 일정이 없습니다.','hint'));
 const groups=grouped?dayListGroups(items):[{items}];
 for(const group of groups){
  if(grouped){const title=el('h4',group.name+' · '+group.items.length+'건','day-list-group day-list-member-group');title.dataset.key='group-'+group.key;list.append(title)}
  let pending=false;
  for(const item of group.items){
  if(item.timePending&&!pending&&!grouped){list.append(el('h4','시간 미정','day-list-group'));pending=true}
  const line=el('div','','day-list-row');line.dataset.key=item.id;line.dataset.kind=item.kind;if(item.common){line.classList.add('branch-common');line.setAttribute('aria-label','지점 공통')}if(item.id===calendarSearchFocus?.id)line.classList.add('calendar-search-highlight');
  const ownerColumn=!grouped&&calendarBoot.team&&!calendarBoot.member&&!!item.title;
  const info=button('',()=>openDetail(item.id),'day-list-info');
  if(ownerColumn)info.classList.add('day-list-with-owner');
  info.append(el('strong',item.start?item.start.slice(0,5):item.timePending?'시간 미정':'종일','day-list-time'));
  if(ownerColumn)info.append(el('span',dayListOwner(item),'day-list-owner'));
  info.append(el('span',grouped||ownerColumn?(item.title||item.short):item.short,'day-list-title'),
   el('small',(item.common?'지점 공통 · ':'')+item.kind+(item.place?' · '+item.place:''),'day-list-meta'));line.append(info);
  if(item.done)line.append(el('span','✓ 완료','day-list-done'));
  else if(item.member===calendarBoot.uid&&item.kind!=='휴무'&&item.status==='예정'&&item.revision!=null){
   const error=el('div','','panel-error');
   const complete=button('✓ 완료',()=>runButton(complete,error,async()=>{
    const result=await rpc('status',{id:item.id,revision:item.revision,status:'완료'});
    latest.events=latest.events.map(e=>e.id===item.id?{...e,done:true,status:result.status,revision:result.revision}:e);
    dayListUndo={id:item.id,revision:result.revision};
    delete panel.dataset.busy;paintDayList();
    const completed=Array.from(panel.querySelectorAll('.day-list-row')).find(row=>row.dataset.key===item.id);
    if(completed){completed.classList.add('calendar-completed');completed.addEventListener('animationend',()=>completed.classList.remove('calendar-completed'),{once:true})}
    mutate();
   }),'day-list-complete',item.short+' 완료 처리');line.append(complete,error);
  }else if(item.kind!=='휴무'&&item.status)line.append(el('span',item.status,'day-list-status'));
  line.append(button('›',()=>openDetail(item.id),'',item.short+' 상세 보기'));list.append(line);
  }
 }
 if(dayListUndo){const undo=dayListUndo,notice=el('div','','day-list-notice'),error=el('span','','panel-error');const back=button('되돌리기',()=>runButton(back,error,async()=>{
  const result=await rpc('status',{id:undo.id,revision:undo.revision,status:'예정'});
  latest.events=latest.events.map(e=>e.id===undo.id?{...e,done:false,status:result.status,revision:result.revision}:e);dayListUndo=null;delete panel.dataset.busy;paintDayList();mutate();
 }));notice.append(el('span','완료 처리했습니다.'),back,error);list.append(notice)}
 fresh.append(list);
 const footer=el('div','','editor-actions day-list-footer');footer.append(button('＋ 일정 등록',()=>openEditor(null,'new',day),'primary'));fresh.append(footer);
 syncChildren(body,fresh);body.querySelector('.day-list-scroll').scrollTop=scroll;
}

async function offerAndroidWidgetUpdate() {

 const tag='widget-v0.2.13', seen='hwarang-widget-notice-reinstall-'+tag;
 const suppressed=()=>{try{return localStorage.getItem(seen)==='1'}catch{return false}};
 try {
  if(suppressed()) return;
  const response=await fetch('https://api.github.com/repos/poqter/test/releases/tags/'+tag,{credentials:'omit'});
  if(!response.ok) return;
  const release=await response.json();
  const url='https://github.com/poqter/test/releases/download/'+tag+'/hwarang-month-widget.apk';
  if(release.draft || release.prerelease || !release.assets.some(a=>a.browser_download_url===url)) return;
  while(document.querySelector('dialog[open]')) {
   const active=document.querySelector('dialog[open]');
   await new Promise(resolve=>active.addEventListener('close',resolve,{once:true}));
  }
  if(suppressed()) return;
  const panel=document.createElement('dialog'),heading=document.createElement('h2'),description=document.createElement('p');
  panel.className='widget-update-notice';panel.setAttribute('aria-labelledby','widget-update-title');heading.id='widget-update-title';
  const label=document.createElement('label'),checkbox=document.createElement('input');
  checkbox.type='checkbox';label.append(checkbox,document.createTextNode('이번 버전 공지 다시 보지 않기'));
  heading.textContent='화랑 월간 달력 0.2.13 업데이트';
  description.style.whiteSpace='pre-line';
  description.textContent='지점 일정 옆에 피드백 메뉴가 항상 표시됩니다. 새 피드백이 있으면 빨간 점이 붙습니다.\n\n0.2.2 이상은 기존 앱 위에 업데이트하세요. 0.2.1 이하 시험판은 설정 → 애플리케이션에서 화랑 월간 달력을 삭제한 뒤 재설치하고 계정을 연결하세요.';
  const install=document.createElement('a'),close=document.createElement('button');
  install.href=url;install.target='_blank';install.rel='noopener';install.textContent='새 위젯 설치하기';
  close.textContent='닫기';close.onclick=()=>{if(checkbox.checked){try{localStorage.setItem(seen,'1')}catch{}}panel.close()};
  panel.addEventListener('close',()=>panel.remove(),{once:true});
  panel.append(heading,description,label,install,close);document.body.append(panel);panel.showModal();
 } catch { /* An unavailable release must not interrupt the calendar. */ }
}
if(typeof window!=='undefined' && typeof navigator!=='undefined') void offerAndroidWidgetUpdate();

let feedbackPending=false,lastFeedbackEntry=null;
function paintFeedbackBadges(){
 for(const control of document.querySelectorAll('[data-feedback-badge]')){
  control.querySelector('.feedback-dot')?.remove();
  if(feedbackPending){
   const dot=el('span','','feedback-dot');
   dot.setAttribute('aria-label','미확인 피드백 있음');
   dot.style.cssText='display:inline-block;background:#d52c40;width:8px;height:8px;border-radius:50%;margin-left:3px;vertical-align:super';
   control.append(dot);
  }
 }
}
async function refreshFeedbackBadge(){
 const context=calendarBoot;
 if(!context)return;
 try{
  const session=latest?.mobileSession;
  if(!session?.url||!session.token||!session.key)return;
  const response=await fetch(session.url+'/rest/v1/rpc/calendar_feedback_badge',{
   method:'POST',headers:{apikey:session.key,Authorization:'Bearer '+session.token,'Content-Type':'application/json'},
   body:'{}',signal:AbortSignal.timeout(10000)
  });
  if(!response.ok)return;
  const pending=await response.json();
  if(context!==calendarBoot)return;
  feedbackPending=pending===true;paintFeedbackBadges();
 }catch{/* A later refresh retries without interrupting calendar navigation. */}
}
async function openFeedbackInbox(compact,unread=compact,openSingle=false){
 const body=createPanel(compact?'알림':'받은 피드백',!compact);
 const panel=calendarPanel;
 try{
  const rows=await rpc('feedback_inbox',{unread,compact});
  if(calendarPanel!==panel||!panel.open)return;
  if(openSingle&&rows.length===1){await openPersonalFeedback(rows);return;}
  const groups=new Map();
  for(const row of rows){
   if(!groups.has(row.batch_id))groups.set(row.batch_id,[]);
   groups.get(row.batch_id).push(row);
  }
  if(!compact)body.append(button('휴대폰 푸시 설정',openFeedbackPushSettings));
  if(!compact)body.append(button('전체',()=>openFeedbackInbox(false,false)),button('미확인',()=>openFeedbackInbox(false,true)));
  if(!compact && latest.mobileSession?.viewScope?.startsWith('{') &&
     JSON.parse(latest.mobileSession.viewScope).position==='branch_manager')
   body.append(button('지점장이 남긴 피드백',openManagedFeedback));
  const items=Array.from(groups.values());
  for(const records of items){
   const item=records[0],pending=records.filter(row=>row.unread).length;
   const line=button((item.is_reply?'답변 · ':'')+item.day+' · '+item.title+(pending?' · 미확인 '+pending+'건':''),()=>openPersonalFeedback(records));
   body.append(line,el('p',item.author+' · '+item.message.split('\n')[0]));
  }
  if(!items.length)body.append(el('p',unread?'미확인 피드백이 없습니다.':'받은 피드백이 없습니다.'));
  if(compact)body.append(button('전체 피드백 보기',()=>openFeedbackInbox(false)));
 }catch(error){if(calendarPanel===panel)body.append(el('p',error.message,'panel-error'))}
}
async function openPersonalFeedback(records){
 const body=createPanel(records[0].title,true),panel=calendarPanel;
 for(const row of [...records].reverse())body.append(el('h4',row.author),el('p',row.message));
 if(!records[0].is_reply){
  const form=el('form'),input=field(form,'답변','reply','','textarea'),seed=crypto.randomUUID();
  const status=feedback(form);
  const save=button('답변 등록',()=>runButton(save,status,async()=>{
   if(!input.value.trim())throw Error('답변을 입력해 주세요.');
   await rpc('feedback_reply',{seed,review:records[0].review_id,message:input.value.trim()});
   form.replaceChildren(el('p',input.value),el('span','답변 등록됨'));
  }));
  input.maxLength=4000;form.onsubmit=e=>e.preventDefault();form.append(save);body.append(form);
 }
 const ids=records.filter(row=>row.unread).map(row=>row.review_id);
 if(!ids.length)return;
 await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
 if(calendarPanel!==panel||!panel.open||document.hidden)return;
 const context=calendarBoot;
 try{const pending=await rpc(records[0].is_reply?'feedback_reply_read':'feedback_read',{event:records[0].event_id,reviews:ids});if(context===calendarBoot){feedbackPending=pending===true;paintFeedbackBadges()}}
 catch(error){if(calendarPanel===panel)body.append(el('p',error.message,'panel-error'))}
}

async function openManagedFeedback(){
 const body=createPanel('지점장이 남긴 피드백',true),panel=calendarPanel;
 body.append(el('p','관리 열람'));
 try{
  const rows=await rpc('feedback_managed');
  if(calendarPanel!==panel||!panel.open)return;
  const filters=el('div'),employee=field(filters,'직원','employee'),day=field(filters,'날짜','day','','date'),list=el('div');
  function filter(){
   list.replaceChildren();
   for(const row of rows.filter(r=>r.employee.includes(employee.value)&&(!day.value||r.day===day.value)))
    list.append(el('h4',row.day+' · '+row.employee+' · '+row.title),el('p',row.message));
   if(!list.childElementCount)list.append(el('p','해당하는 피드백이 없습니다.'));
  }
  employee.oninput=day.oninput=filter;body.append(filters,list);filter();
 }catch(error){if(calendarPanel===panel)body.append(el('p',error.message,'panel-error'))}
}

async function openFeedbackPushSettings(){
 const body=createPanel('휴대폰 푸시 설정'),panel=calendarPanel,session=latest.mobileSession;
 try{
  const response=await fetch(session.url+'/rest/v1/rpc/feedback_push_enroll',{
   method:'POST',headers:{apikey:session.key,Authorization:'Bearer '+session.token,'Content-Type':'application/json'},body:'{}'
  });
  if(!response.ok)throw Error('알림 연결을 준비하지 못했습니다. 다시 열어 주세요.');
  const setup=await response.json();
  if(calendarPanel!==panel||!panel.open)return;
  const url=new URL('feedback-push.html',document.baseURI);
  url.hash=new URLSearchParams({ticket:setup.ticket,key:setup.key,api:session.key}).toString();
  const link=el('a','이 기기에서 알림 설정 열기');
  link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';
  body.append(el('p','피드백을 받을 휴대폰에서 아래 버튼을 눌러 알림을 허용해 주세요.'),link);
 }catch(error){if(calendarPanel===panel)body.append(el('p',error.message,'panel-error'))}
}
