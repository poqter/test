import { plans, hospitals, fields, amount, extractReceipt, extractDetails, estimate } from "./rules.mjs";
import { openFile, readDocument } from "./documents.mjs";
const $ = id => document.getElementById(id);
const elem = (tag, text, cls) => {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
};
const button = (label, fn) => { const el=elem("button",label); el.type="button"; el.onclick=fn; return el; };
const post = (type, extras) => {
  if (parent !== window) parent.postMessage({isStreamlitMessage:true,type,...extras},location.origin);
};
post("streamlit:componentReady",{apiVersion:1});
let height=0;
const resize = () => {
  const next=Math.ceil(document.body.getBoundingClientRect().height)+4;
  if (height !== next) {height=next;post("streamlit:setFrameHeight",{height});}
};
new ResizeObserver(resize).observe(document.body);
window.addEventListener("message", (event) => {if (event.source === parent && event.origin === location.origin && event.data?.type === "streamlit:render") resize();});
const won = n => n.toLocaleString("ko-KR")+"원";
const def = () => ({covered:"",fund:"",full:"",private:"",visit:"",hospital:"",rx:false,rxp:"",rxf:"",cap:"",deductible:""});
let values=def(), plan=null, compare=new Set(), rows=[], confirmed=false, scanned=false, approvedScan=false;
const makeSlot = () => ({file:null,pdf:null,n:1,angle:0,abort:null,serial:0,loading:false,native:false});
const receipt=makeSlot(), detail=makeSlot();
function control(key,label,{options,checked}={}) {
  const holder=elem("label",label,checked?"check":null);
  let input;
  if (options) {
    input=elem("select");
    for(const op of ["",...options]) {const e=elem("option",op||"선택");e.value=op;input.append(e);}
  } else {
    input=elem("input"); input.type=checked?"checkbox":"text";
    if(!checked){input.inputMode="numeric";input.placeholder="금액 입력";}
  }
  input.dataset.field=key;
  if(checked) input.checked=values[key]; else input.value=values[key];
  input.addEventListener("change",() => {
    values[key]=checked?input.checked:input.value;
    document.querySelectorAll("[data-field='"+key+"']").forEach(other=>{if(other!==input){if(checked)other.checked=input.checked;else other.value=input.value;}});
    if(key==="rx") renderOptions();
    renderResult();
  });
  holder.append(input);
  return holder;
}
const optionsFor = (key) => key==="visit"?["통원","입원"]: key==="hospital"?hospitals:null;
const labels={...fields,visit:"진료 구분",hospital:"의료기관 종류",rxp:"별도 약제비 본인부담금",rxf:"약제비 공단부담금",cap:"계약 잔여 지급 한도",deductible:"1세대 통원 공제액"};
const inputFor=key=>control(key,labels[key],{options:optionsFor(key)});
function renderOptions() {
  $("input-fields").replaceChildren(...["visit","hospital","covered","full","private","fund"].map(inputFor));
  $("extras").replaceChildren(control("rx","같은 통원 처방의 별도 약제비 있음",{checked:true}),
    ...(values.rx?["rxp","rxf"].map(inputFor):[]),inputFor("cap"),...(plan===0||compare.has(0)?[inputFor("deductible")]:[]));
}
function renderPlans() {
  $("generations").replaceChildren(...plans.map((_,i) => {
    const b=button((i+1)+"세대",()=>{plan=i;compare.delete(i);renderPlans();renderOptions();renderResult();});
    b.setAttribute("aria-pressed",String(i===plan)); return b;
  }));
  $("comparison").replaceChildren(...plans.flatMap((_,i)=>i===plan?[]:[(() => {
    const b=button((i+1)+"세대 비교",()=>{if(compare.has(i)) compare.delete(i); else compare.add(i);renderPlans();renderOptions();renderResult();});
    b.setAttribute("aria-pressed",String(compare.has(i)));return b;
  })()]));
}
function getMissing(p) {
  const k=["covered","full","private"].filter(key=>amount(values[key])===null);
  if(!values.visit) k.unshift("visit");
  if(values.visit==="통원"&&p!==0&&!values.hospital) k.push("hospital");
  if(values.visit==="통원"&&p===4&&((amount(values.covered)??0)+(values.rx?(amount(values.rxp)??0):0)>0)&&amount(values.fund)===null) k.push("fund");
  if(values.rx&&amount(values.rxp)===null) k.push("rxp");
  if(values.rx&&p===4&&values.visit==="통원"&&amount(values.rxf)===null) k.push("rxf");
  if(p===0&&values.visit==="통원"&&amount(values.deductible)===null) k.push("deductible");
  if(values.cap.trim()&&amount(values.cap)===null) k.push("cap");
  return k;
}
function metrics(payout,paid) {
  const box=elem("div",undefined,"metrics");
  for(const [label,value] of [["예상 보험금",payout],["예상 최종 환자 부담액",paid-payout]]) {
    const m=elem("p",label,"metric");
    m.append(elem("strong",won(value)));box.append(m);
  }
  return box;
}
function renderResult() {
  const out=$("estimate"), missing=$("missing");
  out.replaceChildren();
  let needs=missing.querySelector(".grid");
  if(!needs){needs=elem("div",undefined,"grid");missing.append(needs);}
  missing.querySelectorAll(":scope > :not(.grid)").forEach(el=>el.remove());
  if(receipt.loading) {needs.replaceChildren();out.append(elem("p","영수증을 읽고 있어요.","hint"));return;}
  if(plan===null) {needs.replaceChildren();out.append(elem("p","가입 세대를 선택하면 예상액을 보여드려요.","hint"));return;}
  const allPlans=[plan,...[...compare].filter(x=>x!==plan).sort((a,b)=>a-b)];
  const requested = [...new Set(allPlans.flatMap(getMissing))];
  for(const el of Array.from(needs.children)){
    const input=el.querySelector("[data-field]");
    const k=input.dataset.field;
    if (!requested.includes(k)) el.remove();
    else if(document.activeElement!==input && input.value!==values[k]) input.value=values[k];
  }
  for(const k of requested){
    if(!needs.querySelector("[data-field='"+k+"']")) needs.append(inputFor(k));
  }
  if(requested.length) missing.prepend(elem("p","계산에 필요한 값만 확인해 주세요.","warning"));
  if(scanned && !approvedScan && !getMissing(plan).length) {
    const confirm=button("스캔에서 읽은 금액 확인",()=>{approvedScan=true;renderResult();});
    const block=elem("div");
    for(const [k,v] of Object.entries(fields)) if(amount(values[k])!==null) block.append(elem("p",v+" "+won(amount(values[k])),"hint"));
    missing.append(elem("p","스캔 인식값을 원본과 대조해 주세요.","warning"),block,confirm);
    return;
  }
  if(scanned&&!approvedScan) return;
  const val = k=>amount(values[k]);
  const rowsValid = confirmed && rows.length > 0 && rows.every(r=>amount(r.won)!==null && r.name.trim())
    && rows.reduce((n,r)=>n+amount(r.won),0)===val("private");
  const subtotal = key=>rowsValid?rows.filter(r=>r.classification===key).reduce((n,r)=>n+amount(r.won),0):0;
  const eligible=subtotal("include"), pending=subtotal("pending");
  for(const p of allPlans) {
    const box=elem("div",undefined,"estimate");
    box.append(elem("h3",plans[p]+(p===plan?" · 가입 세대":" · 비교")));
    if(getMissing(p).length) {if(p!==plan){box.append(elem("p","필요한 값을 확인하면 계산됩니다.","hint"));out.append(box);}continue;}
    if((values.visit==="입원"&&p<3)||(values.rx&&(p<3||values.visit==="입원"))) {
      box.append(elem("p","이 진료·약제비의 공제 조건은 가입 약관 확인이 필요합니다.","warning"));out.append(box);continue;
    }
    const covered=val("covered")+(values.rx?val("rxp"):0);
    const fund=val("fund")===null?null:val("fund")+(values.rx?(val("rxf")??0):0);
    const paid=covered+val("full")+val("private");
    const cap=val("cap")??paid;
    const payout=estimate(p,values.visit,values.hospital,covered,fund,eligible,cap,val("deductible"));
    if(payout===null)continue;
    box.append(metrics(payout,paid));
    if(val("cap")===null)box.append(elem("p","계약 잔여 한도 반영 전 금액","hint"));
    if(val("full")>0||val("private")>eligible) box.append(elem("p","전액본인부담금과 보장 여부를 확인하지 못한 비급여는 기본 예상액에서 제외했습니다.","hint"));
    if(pending) {
      const hypothetical=estimate(p,values.visit,values.hospital,covered,fund,eligible+pending,cap,val("deductible"));
      const extra=elem("details");extra.append(elem("summary","확인 필요 "+won(pending)+"이 인정된다면?"),
        metrics(hypothetical,paid),elem("p","기본 예상 보험금보다 "+won(hypothetical-payout)+" 증가 · 실제 인정 여부는 약관 확인 필요","hint"));
      box.append(extra);
    }
    if(rows.length&&!rowsValid)box.append(elem("p","비급여 합계와 진료 건 확인 전에는 세부내역을 반영하지 않습니다.","warning"));
    box.append(elem("p","대표 약관 기준이며 실제 지급액과 다를 수 있습니다.","hint"));
    out.append(box);
  }
}
function unconfirm() { confirmed=false; $("detail-agreed").checked=false; }
function renderRows() {
  $("rows").replaceChildren(...rows.map((r,i)=>{
    const box=elem("div",undefined,"row");
    const a=elem("input"),b=elem("input"),c=elem("select");
    a.value=r.name; b.value=r.won; b.inputMode="numeric";
    for(const [v,label] of [["pending","확인 필요"],["include","예상액 포함"],["exclude","계산 제외"]]) {const e=elem("option",label);e.value=v;c.append(e);}
    c.value=r.classification;
    for(const [label,input,key] of [["항목명",a,"name"],["금액",b,"won"],["분류",c,"classification"]]) {
      const l=elem("label",label);l.append(input);box.append(l);
      input.onchange=()=>{r[key]=input.value;unconfirm();renderResult();};
    }
    box.append(button("삭제",()=>{rows.splice(i,1);unconfirm();renderRows();renderResult();}));
    return box;
  }));
}
function stop(slot,forget) {
  ++slot.serial;slot.loading=false;slot.abort?.abort();
  if(forget) {void slot.pdf?.destroy();slot.file=slot.pdf=null;slot.angle=0;slot.n=1;slot.native=false;}
}
function renderDocumentControls(slot,isDetail) {
  const dest=$(isDetail?"detail-options":"receipt-options");
  dest.replaceChildren();
  if(slot.pdf&&slot.pdf.numPages>1) {
    const label=elem("label","계산할 페이지"),select=elem("select");
    for(let n=1;n<=slot.pdf.numPages;n++) {const e=elem("option",String(n));e.value=String(n);select.append(e);}
    select.value=String(slot.n);select.onchange=()=>{slot.n=Number(select.value);void process(slot,isDetail);};
    label.append(select);dest.append(label);
  }
  if(slot.file&&!slot.native) {
    const label=elem("label","스캔 방향"),select=elem("select");
    for(const n of [0,90,180,270]) {const e=elem("option",n+"°");e.value=n;select.append(e);}
    select.value=slot.angle;select.onchange=()=>{slot.angle=Number(select.value);void process(slot,isDetail);};
    label.append(select);dest.append(label);
  }
}
function wipeReceipt() {
  values=def();scanned=false;approvedScan=false;
  stop(detail,true);$("detail-file").value="";$("detail-status").textContent="";
  renderDocumentControls(detail,true);
  rows=[];unconfirm();renderRows();renderOptions();
}
async function process(slot,isDetail) {
  stop(slot,false);
  const serial=slot.serial;
  const status=$(isDetail?"detail-status":"read-status");
  const live=s=>{if(serial===slot.serial)status.textContent=s;};
  if(isDetail){rows=[];unconfirm();renderRows();}else{wipeReceipt();}
  if(!slot.file){renderResult();return;}
  slot.loading=true;slot.abort=new AbortController();
  live("문서를 읽는 중…");renderResult();
  try {
    const {text,scanned:fromScan}=await readDocument(slot.file,slot.pdf,slot.n,slot.angle,slot.abort.signal,live);
    if(serial!==slot.serial)return;
    slot.native=!fromScan; renderDocumentControls(slot,isDetail);
    if(isDetail) {
      rows=extractDetails(text).map(r=>({...r,won:String(r.won)}));unconfirm();renderRows();
      live(rows.length?"읽은 비급여 후보를 확인해 주세요.":"항목을 읽지 못했습니다. 필요하면 직접 추가해 주세요.");
    } else {
      const found=extractReceipt(text);
      for(const [k,v] of Object.entries(found)) values[k]=v===null?"":String(v);
      const hasAmounts=Object.keys(fields).some(k=>values[k]!=="");
      scanned=fromScan && hasAmounts;
      live(hasAmounts?(scanned?"스캔 인식 완료 · 결과에서 금액을 확인해 주세요.":"영수증을 읽었습니다."):"금액을 읽지 못했습니다. 원본을 보고 금액을 입력해 주세요.");
      $("edit").open=!hasAmounts;renderOptions();
    }
  } catch {
    live("문서를 읽지 못했습니다. 방향을 바꾸거나 금액을 직접 입력해 주세요.");
    if(serial===slot.serial&&!isDetail)$("edit").open=true;
  } finally {
    if(serial===slot.serial){slot.loading=false;renderResult();}
  }
}
async function selectFile(file,slot,isDetail) {
  stop(slot,true);
  if(isDetail){rows=[];unconfirm();renderRows();}else wipeReceipt();
  const serial=slot.serial, status=$(isDetail?"detail-status":"read-status");
  renderDocumentControls(slot,isDetail);
  if(!file){status.textContent="";renderResult();return;}
  if(file.size>20000000){status.textContent="20MB 이하 PDF·사진을 선택해 주세요.";renderResult();return;}
  status.textContent="문서를 여는 중…";slot.loading=true;renderResult();
  try {
    const pdf=await openFile(file);
    if(serial!==slot.serial){await pdf?.destroy();return;}
    if(pdf?.numPages>60){await pdf.destroy();throw new Error("page limit");}
    slot.file=file;slot.pdf=pdf;
    renderDocumentControls(slot,isDetail);await process(slot,isDetail);
  } catch {
    if(serial!==slot.serial)return;
    status.textContent="파일을 열 수 없습니다. 암호가 없는 PDF·PNG·JPG 또는 직접 입력을 이용해 주세요.";
    slot.loading=false;
    if(!isDetail)$("edit").open=true;
    renderResult();
  }
}
$("receipt").onchange=()=>void selectFile($("receipt").files[0],receipt,false);
$("detail-file").onchange=()=>void selectFile($("detail-file").files[0],detail,true);
$("detail-agreed").onchange=()=>{confirmed=$("detail-agreed").checked;renderResult();};
$("add-row").onclick=()=>{rows.push({name:"",won:"",classification:"pending"});unconfirm();renderRows();renderResult();};
$("reset").onclick=()=>{
  stop(receipt,true);wipeReceipt();plan=null;compare.clear();
  $("receipt").value="";$("read-status").textContent="";
  document.querySelectorAll("details").forEach(el=>{el.open=false;});
  renderDocumentControls(receipt,false);renderOptions();renderPlans();renderResult();$("receipt").focus();
};
window.addEventListener("pagehide",()=>{stop(receipt,true);stop(detail,true);});
renderPlans();renderOptions();renderResult();
$("receipt").disabled=$("detail-file").disabled=false;
