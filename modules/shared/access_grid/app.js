(() => {
'use strict';
const $=id=>document.getElementById(id), modal=$('dialog'), mobile=matchMedia('(max-width:760px)');
const esc=x=>String(x??'').replace(/[<>&"']/g,c=>({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;',"'":'&#39;'}[c]));
const demo=!!window.WORKSPACE_DEMO && window===parent;
let users=[],menus=[],editable=[],history=[],base={},values={},selected=new Set(),expanded=new Set();
let mode='',group='',token='',storage='',pending=false,custom=[],timer,undo=null;
const groups={'상담·분석':['analyzer','silson_estimate','remodeling','consultation_helper','product_compare','comparison_builder','coverage_proposal','insurance_claim_guide','surgery_search'],
 '업무·자료':['contract_image_excel','image_to_pdf','briefing','insurer_portal','sales_activity','insurance_cbt'],
 '비교·계산':['deposit_vs_shortpay','renewal_vs_nonrenewal','silson_generation_comparison','quick_calculators'],
 '실적 관리':['convention','summer','manager_results','commission_calculator']};
const ids=Object.values(groups).flat();
const svg=path=>`<svg viewBox="0 0 16 16" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"><path d="${path}"/></svg>`;
const icons=[svg('M4 8h8'),svg('M2.5 8l3.5 3.5 7.5-8'),svg('M3 7h10v7H3z M5 7V5a3 3 0 0 1 6 0v2')];
const button=(a,label,id='',style='',off=false)=>`<button type="button" data-act="${a}" data-id="${esc(id)}" class="${style}" ${off?'disabled':''}>${label}</button>`;
const option=(v,label,on)=>`<option value="${esc(v)}" ${on?'selected':''}>${esc(label)}</option>`;
const post=(name,data)=>parent.postMessage({isStreamlitMessage:true,type:'streamlit:'+name,...data},'*');
const height=()=>{if(!demo&&parent!==window)post('setFrameHeight',{height:Math.ceil($('console').getBoundingClientRect().height)+3})};
const announce=msg=>{$('toast').textContent=msg;$('toast').hidden=false;clearTimeout(timer);timer=setTimeout(()=>$('toast').hidden=true,3300)};
const heading=u=>[u.head,u.branch,u.position].filter(Boolean).join(' · ');
const staff=id=>users.find(u=>u.uid===id);
const menu=code=>menus.find(m=>m.code===code);
const toggled=(u,m)=>!!values[u.uid][m.code];
const diff=(u,m)=>base[u.uid][m.code]!==values[u.uid][m.code];
const count=u=>editable.filter(m=>toggled(u,m)).length;
const reason=(u,m)=>m.locked?'최고관리자 전용':!m.enabled?'조직에서 사용 중지':!u.workspace?'WORKSPACE 꺼짐':
 m.id==='insurance_cbt'&&!u.academy?'ACADEMY 꺼짐':!toggled(u,m)?'메뉴 제한':'';
const changes=()=>users.flatMap(u=>{
 const changed=editable.filter(m=>diff(u,m));
 const extract=obj=>Object.fromEntries(changed.map(m=>[m.code,obj[u.uid][m.code]]));
 return changed.length?[{uid:u.uid,before:extract(base),after:extract(values)}]:[];
});
function initialize(data){
 if(!data?.token||data.token===token)return;
 token=data.token;pending=false;users=data.directory.users;history=data.directory.history;
 menus=data.menus.slice().sort((a,b)=>ids.indexOf(a.id)-ids.indexOf(b.id));editable=menus.filter(m=>!m.locked);
 base=Object.fromEntries(users.map(u=>[u.uid,Object.fromEntries(menus.map(m=>[m.code,u.permissions.includes(m.code)]))]));
 values=structuredClone(base);selected.clear();expanded.clear();
 storage='ws.presets.45.'+data.scope;
 try{custom=JSON.parse(localStorage.getItem(storage)||'[]').filter(p=>typeof p.name==='string'&&Array.isArray(p.keys))}catch{custom=[]}
 $('people').textContent=users.length+'명';
 $('context').textContent=demo?'가상 직원으로 연습해 보세요. 변경은 이 화면에만 적용됩니다.':'이름을 누르면 해당 직원이 이용할 수 있는 메뉴와 제한 사유를 볼 수 있습니다.';
 rebuild();paint();
}
const dimensions=[['head','본부'],['branch','지점'],['team','팀'],['position','직책']];
const field=(u,key)=>String(key==='position'?u.position||'':u[key+'_id']||'');
function rebuild(resetFrom=-1){
 let pool=users;
 for(const [i,[k,title]] of dimensions.entries()){
  const el=$(k),was=resetFrom>=0&&i>resetFrom?'':el.value;
  const options=new Map(pool.filter(u=>field(u,k)).map(u=>[field(u,k),u[k]+(k==='team'?' 팀':'')]));
  if(pool.some(u=>!field(u,k)))options.set('_',title+' 미지정');
  el.innerHTML=option('',title+' 전체',!was)+[...options].map(([v,label])=>option(v,label,was===v)).join('');
  if(el.value)pool=pool.filter(u=>(field(u,k)||'_')===el.value);
 }
}
function filtered(){
 const q=$('q').value.trim().toLowerCase();
 return users.filter(u=>dimensions.every(([k])=>!$(k).value||$(k).value===(field(u,k)||'_'))
 && [u.name,u.login,heading(u),u.team].join(' ').toLowerCase().includes(q)
 && (!mode||(mode==='changed'?editable.some(m=>diff(u,m)):mode==='limited'?count(u)<editable.length:selected.has(u.uid))));
}
function userLine(u){
 const id=esc(u.uid),name=esc(u.name||u.login),n=count(u),i=users.indexOf(u);
 return `<div class="bar"><label><input type="checkbox" data-user="${id}" aria-label="${name} 선택" ${selected.has(u.uid)?'checked':''}></label>
 <div class="avatar t${i%4}">${esc((u.name||u.login||'·')[0])}</div><div class="user">
 <button data-act="preview" data-id="${id}" title="${esc(u.login)} · 직원 화면 미리보기">${name} <span class="muted">${n}</span></button>
 <small title="${esc(heading(u))}">${esc([u.branch||u.head,u.position].filter(Boolean).join(' · '))}</small></div>
 ${button('row',n===editable.length?'전체 제한':'전체 허용',u.uid,'rowact')}
 ${mobile.matches?button('expand',expanded.has(u.uid)?'접기':'편집',u.uid,'rowact'):''}</div>`;
}
function cell(u,m){
 const on=toggled(u,m),why=reason(u,m);
 return `<button class="tick${diff(u,m)?' dirty':''}" type="button" data-act="cell" data-id="${esc(u.uid)}" data-key="${esc(m.code)}"
 aria-label="${esc(u.name+' '+m.title)}" title="${esc(m.title+' · '+(why||'허용'))}" aria-pressed="${on}" ${m.locked?'disabled':''}>
 ${mobile.matches?esc(m.title)+(m.locked?' · 검수용':''):''}<i>${icons[m.locked?2:Number(on)]}</i></button>`;
}
function paint(resetScroll=false){
 const list=filtered(),scope=$('scope'),table=$('table'),rows=changes(),n=rows.reduce((s,r)=>s+Object.keys(r.after).length,0);
 const focus=document.activeElement,act=focus?.dataset.act,mark=focus?.dataset.user;
 const shown=menus.filter(m=>!group||groups[group].includes(m.id));
 const sel=selected.size,all=list.length&&list.every(u=>selected.has(u.uid)),outside=sel-list.filter(u=>selected.has(u.uid)).length;
 $('bulk').innerHTML=`<div class="summary"><strong>선택 ${sel}명</strong>${outside?'필터 밖 '+outside+'명 포함':''}
 ${button('select',all?'목록 선택 해제':'검색 결과 전체 선택','','clean',!list.length)}
 ${sel?button('none','모두 해제','','clean'):''}</div>${button('preset','권한 프리셋','','',!sel)}${button('copy','권한 복사','','',!sel)}
 ${button('mass','일괄 변경','','soft',!sel)}`;
 scope.innerHTML=`<div class="bar"><b>${list.length}명</b>
 <select id="mode" aria-label="직원 표시">${[['','전체 직원'],['selected','선택한 직원'],['changed','변경된 직원'],['limited','제한된 메뉴 있음']].map(([v,t])=>option(v,t,v===mode)).join('')}</select>
 <select id="group" aria-label="메뉴 분류">${option('','전체 메뉴 · 23개',!group)+Object.keys(groups).map(g=>option(g,g,g===group)).join('')}</select></div>
 <small>${mobile.matches?'편집을 눌러 메뉴를 변경하세요.':'메뉴 제목을 누르면 선택한 직원에게 일괄 적용됩니다.'}　<span class="em">✓ 허용</span>　− 제한　<span class="off">● 변경</span></small>`;
 const [left,top]=[table.scrollLeft,table.scrollTop];
 if(!list.length)table.innerHTML='<div class="empty">조건에 맞는 직원이 없습니다.</div>';
 else if(mobile.matches)table.innerHTML=list.map(u=>`<div class="card ${selected.has(u.uid)?'selected':''}">${userLine(u)}${expanded.has(u.uid)?shown.map(m=>cell(u,m)).join(''):''}</div>`).join('');
 else table.innerHTML=`<table aria-label="메뉴별 허용 현황"><thead><tr><th scope="col"><label class="bar"><input type="checkbox" data-all aria-label="목록 전체 선택" ${all?'checked':''}>직원 · 허용 수</label></th>${shown.map(m=>`<th scope="col">${m.locked?'검수용 보고서<br><small>최고관리자 전용</small>':button('column',esc(m.title)+`<small>${list.filter(u=>toggled(u,m)).length}명 허용</small>`,m.code,'col clean')}</th>`).join('')}</tr></thead>
 <tbody>${list.map(u=>`<tr class="${selected.has(u.uid)?'selected':''}"><th scope="row">${userLine(u)}</th>${shown.map(m=>`<td>${cell(u,m)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
 const check=table.querySelector('[data-all]');if(check)check.indeterminate=!all&&list.some(u=>selected.has(u.uid));
 table.scrollLeft=resetScroll?0:left;table.scrollTop=resetScroll?0:top;
 $('pending').textContent=n?`${rows.length}명 · ${n}건 변경 예정`:'변경 사항 없음';
 document.querySelector('[data-act=review]').disabled=!n||pending;
 document.querySelector('[data-act=reset]').disabled=!n||pending;
 if((act||mark)&&!focus.isConnected){
  const next=[...table.querySelectorAll('button,input')].find(el=>mark?el.dataset.user===mark:act===el.dataset.act&&el.dataset.id===focus.dataset.id&&el.dataset.key===focus.dataset.key);
  next?.focus({preventScroll:true});
 }
 height();
}
function dialog(title,body,primary='',label=''){
 modal.innerHTML=`<div class="line"><h2 id="dt">${esc(title)}</h2>${button('close','닫기','','clean')}</div><div class="dialogbody">${body}</div>${primary?`<div class="actions">${button('close','취소')}${button(primary,label,'','primary')}</div>`:''}`;
 if(!modal.open)modal.showModal();modal.scrollTop=0;
}
function apply(rows,keys,on){
 for(const id of rows)for(const m of editable)if(keys.includes(m.code))values[id][m.code]=typeof on==='function'?on(m):on;
 modal.close();paint();
}
function detail(label,value,sub=''){
 return `<div class="detail"><div>${esc(label)}${sub?'<small>'+esc(sub)+'</small>':''}</div>${value}</div>`;
}
function preview(u){
 dialog((u.name||u.login)+' · 직원 화면 미리보기',`<p>${esc(heading(u))} · ${esc(u.login)}</p><p>변경 예정 권한 기준으로 ${menus.filter(m=>!reason(u,m)).length}개 메뉴를 이용할 수 있습니다. 세부 자료 조회 범위와 계산기별 권한은 그대로 유지됩니다.</p>`+
 menus.map(m=>detail(m.title,reason(u,m)?'<span class="off">'+esc(reason(u,m))+'</span>':'<b class="em">이용 가능</b>')).join(''));
}
function review(rows,restore=false){
 const n=rows.reduce((v,r)=>v+Object.keys(r.after).length,0);
 dialog(restore?'이전 권한 복원 검토':'저장 전 검토',`<b class="em">${rows.length}명 · 메뉴 ${n}건</b><p>${demo?'가상 데이터로만 저장합니다. ':''}아래 항목만 바뀝니다. 직책, 시스템 역할, 브리핑 게시 권한은 유지됩니다.</p>`+
 rows.map(r=>{const u=staff(r.uid);return `<h3>${esc(u.name)} · ${esc(u.login)}</h3><p>${esc(heading(u))}</p>`+Object.keys(r.after).map(k=>detail(menu(k).title,r.after[k]?'<b class="em">제한 → 허용</b>':'<b class="off">허용 → 제한</b>',k==='app.calculator'?'종합 계산기 앱 접근도 함께 변경됩니다.':!u.workspace?'WORKSPACE 꺼짐':k==='academy.assessment'&&!u.academy?'ACADEMY 꺼짐':'')).join('')}).join(''),restore?'undoSave':'save',restore?'검토한 권한 복원':'검토한 권한 저장');
}

function presets(){
 const byId=ids=>editable.filter(m=>ids.includes(m.id)).map(m=>m.code);
 const all=editable.map(m=>m.code);
 return [
  {name:'신입 직원',keys:byId(['briefing','insurance_cbt','insurer_portal','consultation_helper','quick_calculators','insurance_claim_guide','silson_generation_comparison','surgery_search'])},
  {name:'일반 직원',keys:all},
  {name:'팀장',keys:byId(['sales_activity','briefing','consultation_helper','manager_results','convention','summer']),add:true},
  {name:'지점 관리자',keys:byId(['sales_activity','briefing','insurer_portal','manager_results','convention','summer','commission_calculator','contract_image_excel','image_to_pdf']),add:true},
  {name:'임시 제한',keys:byId(['briefing','insurance_cbt'])},...custom];
}
function profileText(){
 const p=presets()[Number($('preset').value)];
 $('presetInfo').innerHTML=`<p>${p.add?'아래 업무 메뉴를 추가로 엽니다. 다른 메뉴와 조직 조회 범위는 유지됩니다.':'아래 메뉴만 허용하고 다른 업무 메뉴는 제한합니다.'}${p.name==='임시 제한'?' 제한은 직접 복원할 때까지 유지됩니다.':''}</p>
 <strong>허용 ${p.keys.length}개</strong><p>${esc(editable.filter(m=>p.keys.includes(m.code)).map(m=>m.title).join(' · ')||'없음')}</p>
 ${Number($('preset').value)>=5?button('deletePreset','이 프리셋 삭제'):''}`;
}
function send(action,rows){
 if(pending)return;
 modal.close();
 if(demo){
  if(action==='refresh'){location.reload();return}
  for(const row of rows){
   for(const record of history)if(record.uid===row.uid)record.latest=false;
   history.unshift({...row,id:String(history.length+1),at_time:new Date().toISOString(),latest:true});
   Object.assign(base[row.uid],row.after);
  }
  values=structuredClone(base);paint();announce('가상 계정 '+rows.length+'명의 권한을 저장했습니다.');return;
 }
 pending=true;$('console').inert=true;$('pending').textContent='최신 권한을 확인하고 있습니다…';
 post('setComponentValue',{value:{action,token,rows},dataType:'json'});
}
function onClick(el){
 const {act,id,key}=el.dataset,u=staff(id),all=editable.map(m=>m.code);
 if(act==='filters'){
  const toggle=$('filters').classList.toggle('expanded');
  el.setAttribute('aria-expanded',String(toggle));el.textContent=toggle?'필터 접기':'조직 필터';return;
 }
 if(act==='close'){modal.close();return}
 if(act==='select'){
  const list=filtered(),remove=list.every(u=>selected.has(u.uid));
  list.forEach(u=>remove?selected.delete(u.uid):selected.add(u.uid));paint();
 }else if(act==='none'){selected.clear();paint()}
 else if(act==='clearFilters'){$('q').value='';mode=group='';dimensions.forEach(([k])=>$(k).value='');rebuild();paint(true)}
 else if(act==='expand'){expanded.has(id)?expanded.delete(id):expanded.add(id);paint()}
 else if(act==='cell'&&!menu(key).locked){apply([id],[key],!values[id][key])}
 else if(act==='row'){apply([id],all,count(u)!==editable.length)}
 else if(act==='column'){
  if(!selected.size){announce('먼저 직원을 선택해 주세요.');return}
  apply(selected,[id],![...selected].every(uid=>values[uid][id]));
 }else if(act==='preview'){preview(u)}
 else if(act==='mass'){
  dialog('일괄 변경 · '+selected.size+'명','<p>선택한 메뉴에만 적용합니다. 나머지 권한은 유지됩니다.</p><select id="action" aria-label="변경 상태"><option value="on">허용</option><option value="off">제한</option></select>'+
   button('allKeys','22개 모두 선택 / 해제')+editable.map(m=>`<label class="detail">${esc(m.title)}<input type="checkbox" name="key" value="${esc(m.code)}"></label>`).join(''),'applyMass','권한표에 반영');
 }else if(act==='allKeys'){const keys=[...modal.querySelectorAll('[name=key]')],next=!keys.every(k=>k.checked);keys.forEach(k=>k.checked=next)}
 else if(act==='applyMass'){
  const keys=[...modal.querySelectorAll('[name=key]:checked')].map(e=>e.value);
  if(!keys.length){modal.querySelector('[name=key]').focus();return}
  apply(selected,keys,$('action').value==='on');
 }else if(act==='copy'){
  dialog('권한 복사 · '+selected.size+'명','<p>복사할 직원의 현재 권한표를 기준으로 22개 업무 메뉴를 맞춥니다. 조직과 직책은 유지됩니다.</p><select aria-label="복사할 직원" id="source">'+users.map(u=>option(u.uid,u.name+' · '+u.login+' · '+(u.branch||u.head||''))).join('')+'</select>','applyCopy','권한표에 반영');
 }else if(act==='applyCopy'){
  const template={...values[$('source').value]};apply(selected,all,m=>template[m.code]);
 }else if(act==='preset'){
  dialog('권한 프리셋 · '+selected.size+'명','<p>업무 메뉴만 구성합니다. 관리자 권한과 브리핑 게시 권한은 부여하지 않습니다.</p><select id="preset" aria-label="프리셋 선택">'+presets().map((p,i)=>option(i,p.name+(i>=5?' · 내 프리셋':''))).join('')+'</select><div id="presetInfo"></div><hr><p>직원 한 명을 선택하면 현재 구성으로 내 프리셋을 만들 수 있습니다.</p>'+button('custom','내 프리셋 만들기','','',selected.size!==1),'applyPreset','권한표에 반영');
  profileText();
 }else if(act==='applyPreset'){
  const p=presets()[Number($('preset').value)];apply(selected,p.add?p.keys:all,m=>p.keys.includes(m.code));
 }else if(act==='custom'){
  dialog('내 프리셋 만들기','<p>이 브라우저에 메뉴 구성과 이름만 저장합니다. 이름에는 개인정보를 입력하지 마세요.</p><input type="text" maxlength="32" id="presetName" aria-label="프리셋 이름" placeholder="예시 · 상담 업무 기본"><p id="validation" role="alert"></p>','createPreset','프리셋 저장');
 }else if(act==='deletePreset'||act==='createPreset'){
  const next=custom.slice();
  if(act==='createPreset'){
   const name=$('presetName').value.trim();
   if(!name||presets().some(p=>p.name===name)){$('validation').textContent='중복되지 않는 이름을 입력해 주세요.';return}
   next.push({name,keys:all.filter(k=>values[[...selected][0]][k])});
  }else next.splice(Number($('preset').value)-5,1);
  modal.close();
  try{localStorage.setItem(storage,JSON.stringify(next));custom=next;announce('내 프리셋을 변경했습니다.')}catch{announce('이 브라우저에서는 프리셋을 저장할 수 없습니다.')}
 }else if(act==='history'){
  dialog('메뉴 권한 변경 이력','<p>최근 변경된 메뉴만 표시합니다. 직원별 마지막 변경은 복원 전에 다시 검토합니다. 다른 수정 사항이 있으면 먼저 저장하거나 취소해 주세요.</p>'+
  (history.map(h=>{const u=staff(h.uid),valid=h.latest&&!changes().length&&Object.keys(h.after).every(k=>base[u.uid][k]===h.after[k]);
   return detail(u.name+' · '+u.login,button('restore',valid?'복원 검토':'복원 불가',h.id,'',!valid),new Date(h.at_time).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})+' · '+Object.keys(h.after).map(k=>menu(k).title+(h.after[k]?' 허용':' 제한')).join(', '))}).join('')||'<div class="empty">복원 가능한 메뉴 변경 이력이 없습니다.</div>'));
 }else if(act==='restore'){
  const h=history.find(x=>x.id===id);undo=[{uid:h.uid,before:h.after,after:h.before,revertId:id}];review(undo,true);
 }else if(act==='review'){review(changes())}
 else if(act==='save'||act==='undoSave'){send('commit',act==='save'?changes():undo)}
 else if(act==='reload'||act==='reset'){
  const refresh=act==='reload';
  if(refresh&&!demo&&!changes().length){send('refresh');return}
  dialog(refresh?'권한표 새로고침':'변경 취소','<p>'+(refresh&&demo?'가상 계정과 이력을 처음 상태로 되돌립니다.':'저장하지 않은 권한 변경을 모두 취소합니다.')+'</p>',refresh?'refresh':'discard',refresh?'다시 불러오기':'변경 취소');
 }else if(act==='discard'){values=structuredClone(base);mode='';modal.close();paint()}
 else if(act==='refresh'){send('refresh')}
}
document.addEventListener('click',e=>{const el=e.target.closest('[data-act]');if(el&&!el.disabled&&!pending)onClick(el)});
document.addEventListener('change',e=>{
 const el=e.target;
 if(el.dataset.user){el.checked?selected.add(el.dataset.user):selected.delete(el.dataset.user);paint();return}
 if(el.hasAttribute('data-all')){onClick({dataset:{act:'select'}});return}
 if(el.id==='preset'){profileText();return}
 if(el.id==='mode')mode=el.value;
 else if(el.id==='group')group=el.value;
 else if(el.closest('#filters'))rebuild(dimensions.findIndex(([k])=>k===el.id));
 else return;
 paint(true);
});
$('q').addEventListener('input',()=>paint(true));
mobile.addEventListener('change',()=>paint(true));
if(demo)initialize(window.WORKSPACE_DEMO);
else if(parent!==window){
 addEventListener('message',e=>{if(e.source===parent&&e.data?.type==='streamlit:render')initialize(e.data.args)});
 new ResizeObserver(height).observe($('console'));
 post('componentReady',{apiVersion:1});
}
})();
