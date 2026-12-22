(function(){
'use strict';
const $=id=>document.getElementById(id), H=globalThis.HWContract;
const say=(id,s)=>{$(id).textContent=s},hide=(id,b=true)=>$(id).hidden=b;
const el=(tag,s='',className='')=>{const e=document.createElement(tag);e.textContent=s;e.className=className;return e};
const button=(t,fun,cls='')=>{const e=el('button',t,cls);e.type='button';e.onclick=fun;return e};
let items=[],selected=null,sub=0,filter='all',running=false,stopping=false,adding=false,saving=false;
const primary={worker:null};
let timer=null,stage='',photo=null,photoURL='',currentToken=0;
let listDirty=true,dupes=new Map(),finalized=false;
let inbox=[],lastIssued='',downloadError='',pendingExport=false,skippedFiles=0;
let preparedBook=null;
function invalidateBook(){
 const link=$('outputName');
 if(link.hasAttribute('href'))URL.revokeObjectURL(link.href);
 link.removeAttribute('href');link.download='';link.hidden=true;link.textContent='';
 preparedBook=null;finalized=false;downloadError='';
}
const rows=()=>items.flatMap(it=>it.result?.rows||[]);
const reports=()=>rows().filter(r=>!r.skip);
function cellWarning(r,i){
 if(r.reviewed.includes(i))return '';
 if(i===15&&dupes.has(r))return '같은 증권번호가 다른 행에도 있음';
 if(i===0&&H.phone.prefix(r.values[0])&&!r.warnings[0])return '일부 가려진 휴대폰 번호';
 const reason=r.warnings[i]||'';
 return i===0&&reason==='별도 위치의 전체 번호 대조'?'':reason;
}
const warn=r=>r.skip?[]:r.values.map((_,i)=>cellWarning(r,i)?i:-1).filter(i=>i>=0);
// A repeated full policy number is an informational notice, not an OCR error.
const exportFlags=r=>warn(r).filter(i=>i!==15||!dupes.has(r)||r.warnings[i]);
const flagged=f=>f.result?.rows.some(r=>warn(r).length);
const selectedRow=()=>selected?.result?.rows[sub];
const shortName=f=>f.file.webkitRelativePath||f.file.name;
function note(msg){clearTimeout(timer);say('toast',msg);hide('toast',false);timer=setTimeout(()=>hide('toast'),5300)}
// Native confirm() is suppressed in an opaque, sandboxed frame.
function confirmChange(message){
 const dialog=el('dialog'),actions=el('div','','buttons');
 const cancel=button('취소',()=>dialog.close()),ok=button('확인',()=>dialog.close('ok'),'primary');
 actions.append(cancel,ok);
 const body=el('p',message);body.style.whiteSpace='pre-line';body.style.marginBottom='18px';
 dialog.append(body,actions);document.body.append(dialog);
 return new Promise(resolve=>{
  dialog.onclose=()=>{dialog.remove();resolve(dialog.returnValue==='ok')};
  dialog.showModal();
 });
}
function duplicates(){
 const pairs=new Map();dupes=new Map();
 for(const r of reports()){
  const n=r.values[15].trim();if(!n||n.includes('*'))continue;
  if(pairs.has(n)){dupes.set(r,true);dupes.set(pairs.get(n),true)}else pairs.set(n,r);
 }
}
function summarize(){
 const pending=items.filter(i=>i.state==='waiting'||i.state==='busy').length;
 const failed=items.filter(i=>i.state==='failed').length,done=items.length-pending-failed;
 const out=reports();
 return {pending,failed,done,out};
}
// Only rectangle offsets, never numbers,
// are reused when the operator explicitly asks to scan the other screenshots.
let phoneHint=null,pickData=null,dragStart=null,readingPick=false;
const pickCanvas=$('pickCanvas'),picker=$('phonePick');
function updatePhoneBar(){
 const r=selectedRow(),p=selected?.result?.phone;
 if(!r||!p)return;
 const matched=p.number&&r.values[0]===p.number;
 const base=p.base===r.values[0],masked=H.phone.prefix(p.base);
 const status=matched?(p.panel?'말풍선에서 전체 번호 확인 · 앞자리 일치':'별도 위치에서 전체 번호 확인 · 앞자리 일치'):
 !base?'직접 입력한 번호':p.state==='original'?'휴대폰 칸의 전체 번호 사용':
 H.phone.notice[p.state]||(p.state==='reverted'?'원래 마스킹 유지':'전체 번호 미확인 · 원래 표기 유지');
 say('phoneState',status);$('phoneState').classList.toggle('matched',!!matched);
 hide('revertMobile',!matched||!masked);$('revertMobile').disabled=running||adding||saving;
 $('pickMobile').disabled=running||adding||saving||!photo?.naturalWidth||!masked;
 $('pickMobile').title=masked?'별도로 표시된 전체 번호를 선택합니다.':'원래 칸의 마스킹된 앞자리가 있어야 자동 비교할 수 있습니다. 직접 입력하려면 A열을 선택하세요.';
}
function pickStatus(s,cls=''){say('pickMessage',s);$('pickMessage').className=cls}
function pickBusy(b){
 readingPick=b;pickCanvas.classList.toggle('wait',b);
 for(const id of ['pickClose','pickZoom','pickAgain','useLocation'])$(id).disabled=b;
 $('applyMobile').disabled=b||!pickData?.found;
}
function paintPick(box){
 if(!photo||!photo.naturalWidth)return;
 const ctx=pickCanvas.getContext('2d'),scale=pickCanvas.width/photo.naturalWidth;
 ctx.drawImage(photo,0,0,pickCanvas.width,pickCanvas.height);
 if(!box)return;
 const [l,t,r,b]=box.map(v=>v*scale),unit=Math.max(1,pickCanvas.width/1200);
 ctx.lineWidth=2*unit;ctx.strokeStyle=pickData?.found?'#047665':'#d54715';
 ctx.strokeRect(l,t,r-l,b-t);
}
function pickPoint(e){
 const rect=pickCanvas.getBoundingClientRect();
 const x=Math.round((e.clientX-rect.left)/rect.width*photo.naturalWidth);
 const y=Math.round((e.clientY-rect.top)/rect.height*photo.naturalHeight);
 return [Math.max(0,Math.min(photo.naturalWidth,x)),Math.max(0,Math.min(photo.naturalHeight,y))];
}
function pickRect(e){
 const [x,y]=pickPoint(e),[a,b]=dragStart;
 return [Math.min(x,a),Math.min(y,b),Math.max(x,a),Math.max(y,b)];
}
function clearPick(){
 dragStart=null;pickData=null;pickBusy(false);paintPick(null);pickStatus('전체 번호가 적힌 부분을 드래그하세요.');
}
$('pickMobile').onclick=()=>{
 if(running||adding||saving||!selectedRow()||!photo?.naturalWidth||!H.phone.prefix(selected.result.phone.base))return;
 const k=Math.min(1,2600/photo.naturalWidth,3000/photo.naturalHeight);
 pickCanvas.width=Math.round(photo.naturalWidth*k);pickCanvas.height=Math.round(photo.naturalHeight*k);
 pickCanvas.classList.remove('zoomed');say('pickZoom','확대');
 $('useLocation').checked=false;clearPick();picker.showModal();$('pickArea').scrollTop=0;$('pickArea').scrollLeft=0;
};
$('pickZoom').onclick=()=>{
 const large=pickCanvas.classList.toggle('zoomed');say('pickZoom',large?'원래 크기':'확대');
 if(large){const b=selected.result.phone.field,ar=$('pickArea');ar.scrollLeft=Math.max(0,b[0]/photo.naturalWidth*pickCanvas.clientWidth-ar.clientWidth/2);ar.scrollTop=Math.max(0,b[1]/photo.naturalHeight*pickCanvas.clientHeight-ar.clientHeight/3)}
};
$('pickAgain').onclick=clearPick;
$('pickClose').onclick=()=>{if(!readingPick)picker.close()};
picker.oncancel=e=>{if(readingPick)e.preventDefault()};
picker.onclose=()=>{pickCanvas.width=1;pickCanvas.height=1;dragStart=pickData=null;pickStatus('')};
pickCanvas.onpointerdown=e=>{
 if(readingPick||e.button!==0||e.isPrimary===false)return;
 e.preventDefault();dragStart=pickPoint(e);pickCanvas.setPointerCapture(e.pointerId);
 pickData=null;pickBusy(false);paintPick(null);pickStatus('번호 전체가 들어오도록 선택한 후 마우스를 놓으세요.');
};
pickCanvas.onpointermove=e=>{if(dragStart&&!readingPick)paintPick(pickRect(e))};
pickCanvas.onpointercancel=()=>{if(!readingPick)clearPick()};
pickCanvas.onpointerup=async e=>{
 if(!dragStart||readingPick)return;
 const box=pickRect(e);dragStart=null;paintPick(box);
 const width=box[2]-box[0],height=box[3]-box[1];
 if(width<30||height<7||width>1200||height>180||width/height<1.5){
  pickStatus('한 줄의 휴대폰 번호만 들어오도록 다시 드래그하세요.','error');return;
 }
 const it=selected;pickBusy(true);pickStatus('선택한 영역을 읽고 원래 앞자리와 대조하고 있습니다.');
 try{
  if(!await authorizeWorkspaceBatch())return;
  await launch();
  const data=await engineRequest({file:it.file,base:it.result.phone.base,pick:box},45000);
  const f=data.found;
  if(f.state!=='matched'){pickStatus(H.phone.notice[f.state]||'전체 번호를 읽지 못했습니다. 숫자를 빠짐없이 선택하거나 A열에 직접 입력하세요.','error');return}
  pickData={found:f,hint:data.hint,it};paintPick(f.box);
  pickStatus('앞자리 일치   ·   '+f.number+'   ·   현재 이미지의 계약 '+it.result.rows.length+'건에 적용합니다.','good');
 }catch(error){pickStatus(error.message,'error')}
 finally{pickBusy(false)}
};
function setPhone(it,found,onlyMasked){
 const p=it.result.phone;
 const prefix=H.phone.prefix(p.base);
 if(!prefix||found.state!=='matched'||!H.phone.full(found.number)||!found.number.startsWith(prefix))return false;
 let changed=false;
 for(const r of it.result.rows){
  if(onlyMasked&&(r.skip||r.values[0]!==p.base||r.reviewed.includes(0)))continue;
  r.values[0]=found.number;r.boxes[0]=found.box;r.warnings[0]='별도 위치의 전체 번호 대조';r.reviewed=r.reviewed.filter(i=>i!==0);
  changed=true;
 }
 if(!changed)return false;
 Object.assign(p,{state:'matched',number:found.number,box:found.box,panel:found.panel||null});invalidateBook();return true;
}
$('revertMobile').onclick=async()=>{
 if(running||adding||saving||!selectedRow())return;
 const p=selected.result.phone;
 if(!p.number||!H.phone.prefix(p.base)||!await confirmChange('이 이미지에서 자동으로 읽은 전체 번호를 원래 별표 표기로 되돌릴까요? 직접 바꾼 다른 값은 유지됩니다.'))return;
 for(const r of selected.result.rows){
  if(r.values[0]!==p.number)continue;
  r.values[0]=p.base;r.boxes[0]=p.field;delete r.warnings[0];
  if(!r.reviewed.includes(0))r.reviewed.push(0);
 }
 p.state='reverted';delete p.number;delete p.box;delete p.panel;invalidateBook();refresh();details();
};
$('applyMobile').onclick=async()=>{
 if(!pickData||readingPick||saving||adding||running||pickData.it!==selected)return;
 const {it,found,hint}=pickData,also=$('useLocation').checked;
 const p=it.result.phone;
 if(it.result.rows.some(r=>r.values[0]!==p.base&&r.values[0]!==found.number)&&!await confirmChange('이미 입력한 번호가 있습니다. 이 이미지의 모든 계약을 방금 확인한 번호로 바꿀까요?'))return;
 if(also&&!await authorizeWorkspaceBatch())return;
 if(!setPhone(it,found,false))return;
 picker.close();details();refresh();if(!also){note('현재 이미지에 전체 번호를 반영했습니다.');return}
 phoneHint=hint.slice();
 const others=items.filter(other=>other!==it&&['masked','unread'].includes(other.result?.phone?.state)&&other.result.rows.some(r=>!r.skip&&r.values[0]===other.result.phone.base&&!r.reviewed.includes(0)));
 if(!others.length){note('다음 이미지도 같은 위치를 참고해 번호를 찾습니다.');return}
 running=true;stopping=false;let used=0,tried=0,errors=0;
 try{
  for(const other of others){
   if(stopping||!primary.worker)break;
   const otherPhone=other.result.phone;
   const use=H.phone.absolute({s:other.result.width/1332,header:{A:otherPhone.field},w:other.result.sourceWidth,h:other.result.sourceHeight},phoneHint);
   stage='휴대폰 위치 대조 중 · '+(++tried)+' / '+others.length;refresh();
   try{
    const res=await engineRequest({file:other.file,pick:use,base:otherPhone.base},45000);
    if(setPhone(other,res.found,true)){used++;if(selected===other)details()}
   }catch{errors++}
  }
 }finally{
  running=false;stopping=false;stage='';refresh();notice();
  note('다른 이미지 '+tried+'장 확인 · '+used+'장 추가 반영'+(errors?' · 실패 '+errors+'장':''));
 }
};

function reportProgress({pending,failed,done,out},percent){
 const inProgress=running||adding||saving;
 const finished=!inProgress&&!pending,ready=finished&&out.length>0;
 const paused=!inProgress&&pending>0;
 const excluded=rows().filter(r=>r.skip).length;
 const info=[];
 if(failed)info.push('읽지 못한 이미지 '+failed+'장 제외');
 if(practicing())info.push('가상 이미지 연습용');
 if(dupes.size)info.push('증권번호가 겹치는 '+dupes.size+'행 포함');
 if(excluded)info.push('직접 제외한 계약 '+excluded+'건');
 if(skippedFiles)info.push('지원하지 않는 파일 '+skippedFiles+'개 제외');
 if(inbox.length)info.push('추가로 받은 파일 '+inbox.length+'개 대기');
 const title=saving?'엑셀 파일을 만드는 중입니다':adding?'이미지를 정리하고 있습니다':
    running?'계약 정보를 읽고 있습니다':paused?'잠시 멈췄습니다':
    !out.length?'저장할 계약이 없습니다':downloadError?'엑셀 파일을 확인해 주세요':
    preparedBook?'계약 '+out.length+'건의 엑셀 파일이 준비됐습니다':
    lastIssued?'수정한 내용이 있습니다':'계약 '+out.length+'건을 정리했습니다';
 const description=saving?'파일을 준비하고 있습니다.':adding?'파일명 순서를 확인합니다.':
    running?'이미지를 모두 읽으면 엑셀 파일 한 개가 준비됩니다.':
    paused?'이어서 추출하면 남은 이미지까지 한 파일로 정리합니다.':
    !out.length?(failed?'실패 목록에서 파일을 확인하거나 다른 이미지를 선택하세요.':'제외한 계약을 복원하면 엑셀을 받을 수 있습니다.'):
    downloadError?downloadError:finalized?'다운로드를 요청했습니다. 파일이 보이지 않으면 아래 파일명을 눌러 저장하세요.':
    lastIssued?'수정본을 받으면 변경한 내용이 새 파일에 반영됩니다.':'‘엑셀 다운로드’를 누르면 파일이 저장됩니다.';
 $('autoPanel').classList.toggle('complete',ready&&!downloadError);
 $('autoPanel').classList.toggle('inProgress',inProgress);
 $('autoPanel').classList.toggle('failedAll',finished&&(!out.length||!!downloadError));
 say('resultTitle',title);say('resultInfo',description);
 hide('outputName',!ready||!finalized);say('outputName',lastIssued);
 if(ready){
  const checks=out.reduce((n,r)=>n+exportFlags(r).length,0);
  if(checks)info.push('엑셀에서 확인할 항목 '+checks+'개를 노란색으로 표시합니다.');
 }
 const warnings=info.join('   ·   ');
 say('extraInfo',warnings);hide('extraInfo',!warnings);
 hide('failedList',!failed||inProgress);
 if(failed&&!inProgress){
   say('failedHeader','제외된 이미지 '+failed+'장 보기');
   const list=$('failedNames');list.replaceChildren();
   for(const it of items)if(it.state==='failed')list.append(el('li',shortName(it)+' — '+(it.error||'추출 실패')));
 }
 say('phase',stage||(adding?'파일을 정리하고 있습니다.':pending?'남은 이미지 '+pending+'장':
   '완료한 이미지 '+done+'장'+' · 계약 '+out.length+'건'));
 hide('run',adding||saving||(!running&&!pending&&!failed));
 hide('export',inProgress||!out.length);
 say('exportText',paused?'완료분만 받기':finalized?'엑셀 다시 받기':lastIssued?'수정본 받기':'엑셀 다운로드');
 hide('newBatch',inProgress||!!pending);
 hide('more',inProgress);
 hide('reset',inProgress);
 $('pct').textContent=percent+'%';
}
function refresh(){
 updatePhoneBar();
 duplicates();
 const {pending,failed,done,out}=summarize();
 hide('intro',items.length>0);hide('workspace',!items.length);
 $('more').disabled=running||adding||saving||practicing();$('reset').disabled=running||adding||saving;
 $('run').disabled=adding||saving||stopping||(!running&&!pending&&!failed);
 $('export').disabled=running||adding||saving||!out.length;
 say('run',running?(stopping?'일시정지 중':'일시정지'):pending?'이어서 추출':'실패 재시도');
 say('total',items.length+'장');
 const stats=[['이미지',items.length+'장'],['완료',done+'장'],['계약',out.length+'건'],['전체 번호',out.filter(r=>H.phone.full(r.values[0])).length+'건'],['실패',failed+'장']];
 const c=$('counts');c.replaceChildren();for(const [label,n] of stats){const span=el('span',label);span.append(el('b',n));c.append(span)}
 const percent=items.length?Math.floor(100*(done+failed)/items.length):0;
 $('progress').value=percent;
 reportProgress({pending,failed,done,out},percent);
 say('cacheLabel',done?'이 화면에서만 작업 기록 유지':'파일명 숫자 순으로 정렬');
 if(items.length&&$('review').open)queue();
}
function queue(){
 const slot=$('list');
 if(listDirty){slot.replaceChildren();items.forEach((it,n)=>{
  const entry=button('',()=>select(it),'qitem');entry.title=shortName(it);
  const center=el('div','','qi'),desc=el('small'),state=el('span','','status');
  center.append(el('span',it.file.name,'filename'),desc);
  entry.append(el('span',String(n+1).padStart(2,'0'),'idx'),center,state);slot.append(entry);
  it.ui={entry,desc,state};
 });slot.append(el('div','해당하는 이미지가 없습니다.','muted'));listDirty=false}
 let visible=0;
 for(const it of items){
  const {entry,desc,state}=it.ui,selectedNow=it===selected,alert=flagged(it);
  entry.hidden=filter==='warn'?!alert:filter==='failed'?it.state!=='failed':false;
  if(!entry.hidden)visible++;
  entry.classList.toggle('sel',selectedNow);
  const n=it.result?.rows.filter(x=>!x.skip).length;
  const label=it.state==='ok'?(alert?'확인':n?'완료':'제외'):it.state==='failed'?'실패':it.state==='busy'?'추출 중':'대기';
  const hint=it.state==='ok'?('계약 '+n+'건'):it.state==='failed'?'원본 확인':Math.max(1,Math.round(it.file.size/1024)).toLocaleString()+' KB';
  if(hint!==desc.textContent)desc.textContent=hint;
  state.className='status '+(it.state==='failed'?'bad':alert?'warn':it.state==='ok'?'ok':'');
  if(state.textContent!==label)state.textContent=label;
 }
 slot.lastElementChild.hidden=visible>0;
}
function setFilter(which){
 filter=which;for(const b of document.querySelectorAll('[data-f]'))b.classList.toggle('sel',b.dataset.f===which);
 if(!items.length)return;queue();
 if(selected?.ui?.entry.hidden){const it=items.find(i=>!i.ui.entry.hidden);if(it)select(it)}
}
function draw(index=-1){
 const can=$('preview'),ctx=can.getContext('2d');
 if(!photo?.naturalWidth)return;
 const r=selectedRow(),result=selected.result;
 const refHeight=photo.naturalHeight;
 const y0=result?Math.max(0,Math.floor(Math.min(result.phone.field[1]-48*result.width/1332,(result.phone.box||result.phone.field)[1]-12))):0;
 const h=result?Math.min(refHeight-y0,Math.max(result.end,(result.phone.box||result.phone.field)[3])+Math.ceil(10*result.width/1332)-y0):Math.min(refHeight,Math.ceil(photo.naturalWidth*.36));
 const k=Math.min(1,2400/photo.naturalWidth);can.width=Math.ceil(photo.naturalWidth*k);can.height=Math.min(4096,Math.ceil(h*k));
 ctx.scale(k,k);ctx.drawImage(photo,0,-y0);
 if(r&&index>=0){
  const [x,y,x2,y2]=r.boxes[index];
  ctx.strokeStyle='#e5480e';ctx.lineWidth=3/k;ctx.strokeRect(x-2,y-y0-2,x2-x+4,y2-y+4);
 }
}
function release(){
 if(photoURL)URL.revokeObjectURL(photoURL);photoURL='';photo=null;$('big').removeAttribute('src');
 $('preview').width=1;$('preview').height=1;
}
function select(it,i=0){
 if(it!==selected){
  release();selected=it;
  const token=++currentToken;hide('screen');$('zoom').disabled=true;
  if(it.file.size<=67108864){
   photoURL=URL.createObjectURL(it.file);photo=new Image();
   photo.onload=()=>{if(token===currentToken){hide('screen',false);$('zoom').disabled=false;updatePhoneBar();draw()}};
   photo.onerror=()=>{if(token===currentToken)hide('screen')};
   photo.src=photoURL;
  }
 }
 sub=i;say('selected',it.file.name);details();queue();draw();
 if($('review').open&&!it.ui.entry.hidden)it.ui.entry.scrollIntoView({block:'nearest'});
}
function openFull(){if(photoURL&&photo?.naturalWidth){$('big').src=photoURL;$('full').showModal()}}
function notice(){
 updatePhoneBar();
 const r=selectedRow();if(!r)return;
 const flags=warn(r);
 let lines=flags.map(j=>H.fields[j]+' · '+cellWarning(r,j));if(r.skip)lines=['이 계약은 엑셀에서 제외됩니다.'];
 hide('attention',lines.length===0);say('attention',lines.join('   /   '));
 say('editInfo',r.skip?'저장 제외':flags.length?flags.length+'개 항목 확인 필요':'수정은 이 계약에만 적용됩니다.');
 $('verify').disabled=!flags.length;$('next').disabled=!reports().some(x=>warn(x).length);
 const labels=[...$('grid').children];
 labels.forEach((label,i)=>{label.classList.toggle('flag',flags.includes(i));label.querySelector('i').textContent=flags.includes(i)?'확인':''});
}
function details(){
 const it=selected;if(!it)return;
 const r=selectedRow(),rowset=it.result?.rows||[];
 hide('editor',!r);hide('empty',!!r);say('empty','');
 if(!r){
  say('empty',it.error||(it.state==='busy'?'이 화면의 계약을 읽고 있습니다.':'추출을 시작하면 이곳에서 계약별 내용을 확인할 수 있습니다.'));
  if(it.state==='failed')$('empty').append(button('이 파일 다시 읽기',async()=>{if(!running&&!adding&&!saving&&await authorizeWorkspaceBatch()){it.state='waiting';it.error='';run([it])}}));
  return;
 }
 const tabs=$('tabs');tabs.replaceChildren();rowset.forEach((row,i)=>{
  const b=button('계약 '+(i+1),()=>select(it,i),(sub===i?'sel':'')+(row.skip?' excluded':''));
  tabs.append(b);
 });
 say('skip',r.skip?'저장 목록에 복원':'이 계약 제외');
 const grid=$('grid');grid.replaceChildren();
 r.values.forEach((value,i)=>{
  const label=el('label','',({5:'addr',6:'product',14:'job',15:'policy'})[i]||'');
  const field=el('input');field.type='text';field.value=value;field.disabled=r.skip;field.maxLength=650;
  field.setAttribute('autocomplete','off');field.spellcheck=false;
  field.setAttribute('aria-label',H.fields[i]);field.title=value;
  field.onfocus=()=>draw(i);field.onblur=()=>draw();
  field.oninput=()=>{
   const v=field.value;r.values[i]=v;field.title=v;
   r.reviewed=r.reviewed.filter(k=>k!==i);
   if(H.valid('ABCDEFGHIJKLMNOP'[i],v))delete r.warnings[i];else r.warnings[i]='값 또는 형식 확인';
   if(i===7||i===8){
    if(H.isDay(r.values[7])&&H.isDay(r.values[8])&&r.values[7]>r.values[8])r.warnings[8]='만기일자가 계약일자보다 빠름';
    else if(r.warnings[8]==='만기일자가 계약일자보다 빠름')delete r.warnings[8];
   }
   invalidateBook();refresh();notice();
  };
  const title=el('span');title.append(el('em','ABCDEFGHIJKLMNOP'[i]),document.createTextNode(H.fields[i]),el('i'));
  label.append(title,field);label.classList.toggle('disabled',r.skip);grid.append(label);
 });
 notice();draw();
}
function next(){
 const a=items.flatMap(it=>it.result?.rows.map((r,i)=>[it,i,r])||[]);
 let k=a.findIndex(x=>x[2]===selectedRow());
 for(let n=1;n<=a.length;n++){
  const [it,i,r]=a[(k+n)%a.length],flags=warn(r);
  if(flags.length){if(filter==='failed')setFilter('all');select(it,i);$('grid').children[flags[0]].querySelector('input').focus();return}
 }
 note('확인이 필요한 항목을 모두 검토했습니다.');
}
$('verify').onclick=()=>{const r=selectedRow();if(!r)return;r.reviewed=[...new Set([...r.reviewed,...warn(r)])];invalidateBook();refresh();notice();if(filter==='warn'&&!flagged(selected))next()};
$('next').onclick=next;
$('skip').onclick=()=>{const r=selectedRow();if(!r)return;r.skip=!r.skip;invalidateBook();refresh();details()};
function clearView(){
 currentToken++;phoneHint=null;release();selected=null;sub=0;items=[];listDirty=true;filter='all';dupes.clear();
 lastIssued='';invalidateBook();skippedFiles=0;stage='';
 $('review').open=false;$('failedList').open=false;
 for(const b of document.querySelectorAll('[data-f]'))b.classList.toggle('sel',b.dataset.f==='all');
 for(const id of ['list','grid','tabs','attention','empty','selected','failedNames'])$(id).replaceChildren();
 hide('editor');hide('screen');hide('toast');
}
const examples=new WeakSet();
const practicing=()=>items.length>0&&examples.has(items[0].file);
let workspaceCheck=null;
function authorizeWorkspaceBatch(){
 if(parent===window)return Promise.resolve(false);
 if(workspaceCheck){note('권한 확인 중입니다. 잠시 후 다시 시도하세요.');return Promise.resolve(false)}
 const nonce=Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
 return new Promise(resolve=>{
  const timer=setTimeout(()=>workspaceCheck?.finish(false,'이용 권한 확인 시간이 초과됐습니다.'),20000);
  workspaceCheck={nonce,finish(allowed,reason){
   clearTimeout(timer);workspaceCheck=null;
   if(!allowed){const message=reason||'이관 DB정리 이용 권한이 없습니다.';note(message);if(picker.open)pickStatus(message,'error')}
   resolve(allowed);
  }};
  parent.postMessage({type:'hw-contract-request',nonce},'*');
 });
}
window.addEventListener('message',e=>{
 const v=e.data;
 if(parent!==window&&e.source===parent&&v?.type==='hw-contract-grant'&&workspaceCheck&&v.nonce===workspaceCheck.nonce)
  workspaceCheck.finish(v.allowed===true,v.reason);
});
new ResizeObserver(()=>parent.postMessage({type:'hw-contract-size',height:document.body.offsetHeight},'*')).observe(document.body);
async function addFiles(input,append=false,defer=false){
 if(!input.length)return;
 if(readingPick||picker.open||running&&!pendingExport){note('번호 위치 지정 작업이 끝난 뒤 추가하세요.');return}
 if(saving){note('저장이 끝나면 이미지를 추가할 수 있습니다.');return}
 const allowed=[...input].filter(f=>/\.(png|jpeg|jpg|webp|bmp)$/i.test(f.name));
 if(!allowed.length){note('PNG, JPG, WebP 또는 BMP 파일을 선택해 주세요.');return}
 if(items.length&&(practicing()!==examples.has(allowed[0]))&&(running||adding||append||summarize().pending)){
  note('가상 이미지와 업무 자료는 한 목록에 섞을 수 없습니다. 연습을 마치고 새로 선택해 주세요.');return;
 }
 if(running||adding){
  if(items.length+inbox.length+allowed.length>1000){note('한 번에 1,000장까지 선택할 수 있습니다.');return}
  inbox.push(...allowed);skippedFiles+=input.length-allowed.length;refresh();return;
 }
 if(!await authorizeWorkspaceBatch()){if(pendingExport)return settle(true);return}
 if(running||adding||saving||readingPick||picker.open)return;
 const freshBatch=!append&&!summarize().pending;
 const old=new Set(freshBatch?[]:items.map(it=>it.signature)),fresh=[];
 for(const f of allowed){
  const id=JSON.stringify([f.webkitRelativePath||f.name,f.size,f.lastModified]);
  if(old.has(id))continue;old.add(id);
  fresh.push({file:f,signature:id,state:'waiting',result:null});
 }
 if(!fresh.length){note('이미 목록에 있는 파일입니다.');return settle(defer)}
 if(fresh.length+(freshBatch?0:items.length)>1000){note('한 번에 1,000장까지 선택할 수 있습니다.');return}
 adding=true;
 if(freshBatch&&items.length){clearView()}
 skippedFiles+=input.length-allowed.length;
 lastIssued='';downloadError='';pendingExport=true;
 items.push(...fresh);items.sort((a,b)=>H.order(a.file.name,b.file.name)||H.order(shortName(a),shortName(b)));
 listDirty=true;invalidateBook();filter='all';refresh();
 if($('review').open){setFilter('all');if(!selected)select(items[0])}
 let index=0;
 for(const it of fresh){
  index++;
  if(it.file.size>67108864||!it.file.size){it.state='failed';it.error='파일 크기를 확인하세요. 한 장당 64MB 이하만 지원합니다.';continue}
  if(index%12===0){stage='이미지 정리 중 · '+index+' / '+fresh.length;refresh();await new Promise(resolve=>setTimeout(resolve,1))}
 }
 adding=false;stage='';
 if($('review').open)details();
 return settle(defer);
}
function settle(defer=false){
 if(inbox.length)return addFiles(inbox.splice(0),true,defer);
 const {pending,out}=summarize();
 if(pending&&!defer)return run();
 if(!pending&&pendingExport){
  pendingExport=false;
  if(out.length)prepareBook(out);
 }
 refresh();
}
function engineRequest(payload,millis,slot=primary){
 return new Promise((resolve,reject)=>{
  const w=slot.worker;const timer=setTimeout(()=>{w.terminate();if(slot.worker===w)slot.worker=null;reject(Error('인식 시간이 초과됐습니다. 이 파일을 다시 시도하세요.'))},millis);
  w.onmessage=e=>{clearTimeout(timer);if(e.data.error)reject(Error(e.data.error));else resolve(e.data)};
  w.onerror=e=>{clearTimeout(timer);w.terminate();if(slot.worker===w)slot.worker=null;reject(Error('인식 기능을 열 수 없습니다. 최신 Edge 또는 Chrome에서 다시 열어 주세요.'))};
  w.postMessage(payload);
 });
}
async function launch(slot=primary){
 if(slot.worker)return;
 const url=URL.createObjectURL(new Blob([Uint8Array.from(atob($('engine').textContent.trim()),c=>c.charCodeAt(0))],{type:'text/javascript'}));
 try{
  slot.worker=new Worker(url);
  await engineRequest({models:$('models').textContent.trim().split('|')},90000,slot);
 }catch{
  slot.worker?.terminate();slot.worker=null;
  throw Error('인식 기능을 열지 못했습니다. 최신 Edge 또는 Chrome에서 WORKSPACE를 다시 열어 주세요.');
 }finally{URL.revokeObjectURL(url)}
}
async function run(selection){
 if(running||adding||saving)return;
 const seq=selection||items.filter(i=>i.state==='waiting');
 if(!seq.length)seq.push(...items.filter(i=>i.state==='failed'));
 if(!seq.length)return;
 running=true;stopping=false;invalidateBook();lastIssued='';pendingExport=true;stage='한글 인식 준비 중…';refresh();
 // Keep results attached to the sorted items, never to completion order.
 // Cap at two models. Use one for short batches, low memory or large files.
 const cores=navigator.hardwareConcurrency||1,mem=navigator.deviceMemory;
 const parallel=seq.length>=4&&cores>=4&&(mem?mem>=8:cores>=8)&&seq.every(it=>it.file.size<=8388608);
 const secondary={worker:null};
 let cursor=0;
 async function consume(slot){
  while(!stopping&&cursor<seq.length){
   try{await launch(slot)}catch(error){
    if(slot===primary)note(error.message);
    return; // The other worker, if available, can finish the queue.
   }
   if(stopping||cursor>=seq.length)return;
   const it=seq[cursor++];
   if(it.file.size>67108864||it.file.size===0){it.state='failed';it.error='파일 크기를 확인하세요.';continue}
   it.state='busy';it.error='';stage=it.file.name+' 읽는 중';refresh();if(it===selected)details();
   try{
    const response=await engineRequest({file:it.file,hint:phoneHint},150000,slot);
    it.result=response.result;it.state='ok';
   }catch(error){it.state='failed';it.error=error.message}
   refresh();if(it===selected)details();else if(selectedRow())notice();
  }
 }
 try{
  await Promise.all(parallel?[consume(primary),consume(secondary)]:[consume(primary)]);
  if(!stopping)for(const it of seq.slice(cursor)){
   it.state='failed';it.error='인식 기능을 열지 못했습니다. 다시 시도해 주세요.';
  }
 }finally{
  secondary.worker?.terminate();
 }
 const paused=stopping;
 stage='';running=stopping=false;
 if($('review').open){if(!selectedRow()||selected?.state==='failed')details();else notice()}
 return settle(paused);
}
$('run').onclick=()=>{if(running){stopping=true;stage='현재 이미지 처리 후 멈춥니다.';refresh()}else return authorizeWorkspaceBatch().then(ok=>{if(ok)return run()})};
// Prepare locally. Only a user action may start a download.
function prepareBook(out){
 try{
  preparedBook=H.makeBook(out.map(r=>r.values),out.map(exportFlags));
  downloadError='';
 }catch{
  preparedBook=null;
  downloadError='파일을 만들지 못했습니다. 다운로드 버튼을 눌러 다시 시도해 주세요.';
 }
}
function downloadBook(){
 if(running||adding||saving)return;
 const {out,pending}=summarize();
 if(!out.length)return;
 saving=true;downloadError='';refresh();
 try{
  if(!preparedBook)prepareBook(out);
  if(!preparedBook)return;
  // The file name doubles as a native Save As link until the workbook changes.
  const a=$('outputName');
  if(!a.hasAttribute('href'))a.href=URL.createObjectURL(preparedBook);
  const t=new Date(),two=v=>String(v).padStart(2,'0');
  const stamp=t.getFullYear()+'-'+two(t.getMonth()+1)+'-'+two(t.getDate())+'_'+two(t.getHours())+two(t.getMinutes())+two(t.getSeconds());
  a.download=(practicing()?'이관DB정리_가상예시_':'보험계약_')+stamp+'_'+out.length+'건'+(pending?'_완료분':'')+'.xlsx';
  a.click();
  lastIssued=a.download;finalized=!pending;
 }catch(err){
  finalized=false;lastIssued='';downloadError='다운로드를 시작하지 못했습니다. 다운로드 버튼을 다시 눌러 주세요.';
  note(downloadError);
 }finally{
  saving=false;refresh();
 }
}
$('export').onclick=downloadBook;
$('review').ontoggle=()=>{
 if(!$('review').open||!items.length)return;
 queue();if(!selected)select(items[0]);else{details();draw()}
};
$('reset').onclick=async()=>{
 if(adding||running||saving||!await confirmChange('현재 목록과 이 작업의 임시 기록을 지울까요?\n원본 이미지와 이미 저장한 엑셀은 그대로 남습니다.'))return;
 saving=true;refresh();
 primary.worker?.terminate();primary.worker=null;pendingExport=false;inbox=[];clearView();
 saving=false;refresh();
};
for(const b of document.querySelectorAll('[data-pick]'))b.onclick=()=>$(b.dataset.pick).click();
for(const id of ['files','folder','appendFiles'])$(id).onchange=e=>{const set=Array.from(e.target.files);e.target.value='';return addFiles(set,id==='appendFiles')};
for(const b of document.querySelectorAll('[data-f]'))b.onclick=()=>setFilter(b.dataset.f);
$('help').onclick=()=>{
 hide('exampleGuide',!!items.length||running||adding||!!workspaceCheck);
 $('guide').showModal();
};
$('tryExamples').onclick=()=>{
 $('guide').close();
 if(items.length||running||adding||workspaceCheck)return;
 const files=Object.entries(JSON.parse($('examples').textContent)).reverse().map(([name,data])=>{
  const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0));
  const file=new File([bytes],name,{type:name.endsWith('.png')?'image/png':'image/webp'});
  examples.add(file);return file;
 });
 return addFiles(files);
};
$('zoom').onclick=$('screen').onclick=openFull;
for(const b of document.querySelectorAll('[data-close]'))b.onclick=()=>b.closest('dialog').close();
window.addEventListener('dragover',e=>{e.preventDefault();document.body.classList.add('drag')});
window.addEventListener('dragleave',e=>{if(!e.relatedTarget)document.body.classList.remove('drag')});
window.addEventListener('drop',e=>{e.preventDefault();document.body.classList.remove('drag');return addFiles(Array.from(e.dataTransfer.files))});
window.addEventListener('beforeunload',e=>{if(running||adding||(!finalized&&reports().length)){e.preventDefault();e.returnValue=''}});
refresh();
})();
