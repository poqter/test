import { isItemized, itemizedPage, pairStatements, canUseItemizedEvidence } from "./receipt_pair.mjs";
import { plans, hospitals, fields, amount, extractReceipt, extractDetails } from "./rules.mjs";
import { pageCandidate, receiptSpend, summarizePdf, pixelDigest } from "./pdf_rollup.mjs";
import { pdfPageConcurrency, readPagesInOrder } from "./page_queue.mjs";
import { closeOcr, ocrSession, openFile, readDocument } from "./documents.mjs";
import { missingForVisit, estimateVisit, summarizeVisits, receiptDigest } from "./visits.mjs";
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
const queued = [], saved = [];
let currentSource = null, batchEpoch = 0, omitted = 0, counter = 0, explicitBatch = false;
const fileLimit = 12;
let pdfRollup = null, pdfGate = 0, intakeGate = null;
const pdfSections = ["visits","edit","detail","open-edit"];
$("open-edit").onclick=()=>{
  const edit=$("edit");
  edit.open=true;
  edit.querySelector("summary").focus();
  edit.scrollIntoView({block:"nearest"});
};
function requirement(host, text="", required=false){
  let tag=host.querySelector(":scope > .requirement-tag");
  if(!text)tag?.remove();
  else{
    if(!tag){tag=elem("span",text,"requirement-tag");if(host.tagName==="H2")host.append(tag);else host.prepend(tag);}
    if(tag.textContent!==text)tag.textContent=text;
    tag.dataset.required=String(required);
    if(host.tagName==="BUTTON")tag.setAttribute("aria-hidden","true");
  }
  const input=host.querySelector(":scope > :is(input,select)");
  if(required&&text)input?.setAttribute("aria-required","true");
  else input?.removeAttribute("aria-required");
}
function renderReader(){
  const pending=Boolean(pdfRollup?.running||(!pdfRollup&&(receipt.loading||intakeGate===pdfGate)));
  $("receipt-processing").hidden=!pending;
  $("receipt-drop").setAttribute("aria-busy",String(pending));
  $("detail-status").classList.toggle("is-reading",detail.loading);
  const status=$("receipt-processing-text");
  if(pdfRollup?.running){
    $("pdf-stage").textContent=pdfRollup.matching?"세부내역 대조 중":pdfRollup.total?"페이지 읽기 중":"문서 확인 중";
  }
  const text=pending?(pdfRollup?
    (pdfRollup.matching?"세부내역 추가 OCR "+pdfRollup.extraDone+"/"+pdfRollup.extraTotal:
      (pdfRollup.total?"페이지 읽기 ":"문서 확인 중 ")+pdfRollup.read+"쪽"+(pdfRollup.known&&pdfRollup.total?" / "+pdfRollup.total+"쪽 · "+Math.floor(100*pdfRollup.read/pdfRollup.total)+"%":"")):
    "파일 읽는 중…"):"";
  if(status.textContent!==text)status.textContent=text;
  const state=pdfRollup;
  const counts=state?.running?"성공 "+(state.read-state.failed)+" · 실패 "+state.failed+" · 순차 반영 "+state.pages.length+"쪽 · 중복 제외 "+state.duplicates+"쪽":"";
  if($("read-counts").textContent!==counts)$("read-counts").textContent=counts;
}
function endPdfRollup() {
  pdfGate++;
  $("pdf-files").textContent="";
  pdfRollup?.controller.abort();
  pdfRollup=null;
  pdfSections.forEach(k=>$(k).hidden=false);
  $("pdf-rollup").hidden=true;
  $("result-heading").textContent="예상 결과";
  renderBatchFiles();
  $("pdf-common").replaceChildren();
  $("pdf-pair-review").replaceChildren();
  $("pdf-corrections").hidden=true;
  $("pdf-distinct").checked=$("pdf-scan-confirm").checked=false;
}
const pdfOptions=()=>({
  confirmDistinct:$("pdf-distinct").checked,confirmScan:$("pdf-scan-confirm").checked,
  visit:values.visit,hospital:values.hospital,deductible:values.deductible,cap:amount(values.cap),
});
function renderPdfRollup() {
  const state=pdfRollup;
  if(!state)return;
  renderReader();
  const estimateBox=$("pdf-total");
  $("missing").replaceChildren();$("estimate").replaceChildren();estimateBox.replaceChildren();
  $("pdf-rollup").hidden=false;
  $("result-heading").textContent="PDF 합산 결과";
  $("receipt-batch").hidden=true;
  $("pdf-cancel").hidden=!state.running;
  $("pdf-stage").textContent=state.running?"문서 확인 · 페이지 읽기 중":state.cancelled?"중단됨":
    "문서 확인 완료 · 읽기 종료 "+state.read+"쪽 · 순차 반영 "+state.pages.length+"쪽 · 세부내역 대조 완료 · "+(plan===null?"세대 선택 대기":"계산 완료");
  $("pdf-progress").hidden=state.running;
  $("pdf-progress").textContent=state.running
    ? "첨부 문서를 읽는 중 · 확인한 페이지 "+state.pages.length+"쪽"
    : (state.cancelled?"읽기 중단 · 확인한 페이지 "+state.pages.length+"쪽":"읽기 완료 · 확인한 페이지 "+state.pages.length+"쪽");
  if(state.running)return;
  if(state.cancelled){
    $("read-status").textContent="읽기를 중단했습니다. 다시 첨부하면 처음부터 대조합니다.";
    $("pdf-corrections").hidden=true;
    return;
  }
  const {paired,unpaired,conflicts}=state.pairs??=pairStatements(state.pages);
  const accepted=p=>state.accepted.get(p)??new Set();
  const eligible=p=>new Map([...paired].map(([id,detail])=>{
    const ready=(!detail.scanned&&!state.pages[id].scanned)||$("pdf-scan-confirm").checked;
    const total=ready?detail.statement.rows.reduce((sum,row,i)=>
      sum+(!row.excluded&&accepted(p).has(id+":"+i)?row.won:0),0):0;
    return [id,total];
  }));
  const summaries=plan===null?[]:[plan,...compare].map(p=>[p,summarizePdf(p,state.pages,{...pdfOptions(),conflicts,eligibleByPage:eligible(p)})]);
  const hasScans=state.pages.some(p=>p.kind==="candidate"&&p.scanned)||[...paired.values()].some(p=>p.scanned);
  const hasNoKey=state.pages.filter(p=>p.kind==="candidate").length>1&&state.pages.some(p=>p.kind==="candidate"&&!p.identity);
  $("pdf-scan-wrap").hidden=!hasScans;
  $("pdf-distinct-wrap").hidden=!hasNoKey;
  const required=new Set(summaries.flatMap(([,r])=>r.needs));
  const manualKeys=["visit","hospital","deductible"].filter(k=>required.has(k)||values[k]);
  const primary=summaries[0]?.[1], primaryKeys=new Set(primary?.needs??[]);
  const needsResult=Boolean(primary&&!primary.included);
  const scanPending=!$("pdf-scan-confirm").checked&&Boolean(primary?.needsScan);
  const distinctPending=!$("pdf-distinct").checked&&Boolean(primary?.needsDistinct||(scanPending&&hasNoKey));
  requirement($("generation-title"),plan===null&&!state.running&&state.pages.some(p=>p.kind==="candidate")?"필수 선택":"",true);
  requirement($("pdf-scan-confirm").parentElement,
    scanPending?(needsResult?"필수 확인":"추가 확인"):Boolean(primary)&&!$("pdf-scan-confirm").checked&&hasScans?"선택":"",scanPending&&needsResult);
  requirement($("pdf-distinct").parentElement,
    distinctPending?(needsResult?"필수 확인":"추가 확인"):"",distinctPending&&needsResult);
  const correction=$("pdf-common");
  for(const child of [...correction.children]){
    if(!manualKeys.includes(child.querySelector("[data-field]").dataset.field))child.remove();
  }
  for(const key of manualKeys){
    if(!correction.querySelector("[data-field='"+key+"']"))correction.append(inputFor(key));
    const input=correction.querySelector("[data-field='"+key+"']");
    requirement(input.parentElement,required.has(key)?
      (key==="deductible"?(needsResult&&primaryKeys.has(key)?"필수 입력":"추가 입력"):
        (needsResult&&primaryKeys.has(key)?"필수 선택":"추가 선택")):"",needsResult&&primaryKeys.has(key));
  }
  const pending=[...paired].flatMap(([id,detail])=>detail.statement.rows.flatMap((row,i)=>
    row.won&&!row.excluded ? [{id:id+":"+i,row}] : []));
  const review=$("pdf-pair-review");
  const preserveFocus=review.contains(document.activeElement)?document.activeElement.dataset.coverage:null;
  const wasOpen=review.querySelector("details")?.open??false;
  review.replaceChildren();
  for(const reason of state.fileIssues)review.append(elem("p",reason,"warning"));
  if(unpaired){
    const used=new Set(paired.values());
    for(const page of state.pages.filter(p=>p.kind==="itemized"&&!used.has(p))){
      const identity=page.key?.identity?JSON.parse(page.key.identity):[];
      review.append(elem("p",[page.source,...identity,"세부내역 식별 정보 또는 금액 대조 필요"].filter(Boolean).join(" · "),"warning"));
    }
  }
  if(plan!==null&&pending.length){
    const group=elem("details");
    group.open=wasOpen;
    group.append(elem("summary",plans[plan]+" 비급여 확인 · "+accepted(plan).size+"/"+pending.length+"항목 선택"),
      elem("small","가입한 특약에서 보장하는 항목만 체크해 주세요. 체크하지 않은 금액은 예상 보험금에 넣지 않습니다."));
    for(const candidate of pending){
      const {id,row}=candidate, mark=document.createElement("input");
      mark.type="checkbox"; mark.dataset.coverage=id;
      mark.checked=accepted(plan).has(id);
      const host=elem("label",undefined,"check");
      host.append(mark,document.createTextNode(row.name+" ("+row.code+") · "+won(row.won)));
      mark.onchange=()=>{
        const selected=accepted(plan);
        if(mark.checked)selected.add(id);else selected.delete(id);
        state.accepted.set(plan,selected);
        renderPdfRollup();
      };
      group.append(host);
    }
    requirement(group.querySelector("summary"),"선택");
    review.append(group);
    if(preserveFocus)group.querySelector('[data-coverage="'+preserveFocus+'"]')?.focus();
  }
  $("pdf-corrections").hidden=state.running||(!hasScans&&!hasNoKey&&!manualKeys.length&&!state.fileIssues.length&&!unpaired&&!(pending.length&&plan!==null));
  if(paired.size){
    const excluded=[...paired.values()].flatMap(d=>d.statement.rows).filter(r=>r.excluded&&r.won);
    estimateBox.append(elem("p","영수증·세부내역 연결 "+paired.size+"건"+(excluded.length?" · 제증명 등 "+excluded.length+"항목 계산 제외":""),"hint"));
  }
  if(!state.running){
    const holds=unpaired||state.unopened||state.pages.some(p=>p.kind==="unread")||
      (primary&&(primary.unread||primary.blocked||primary.needsScan||primary.needsDistinct));
    $("read-status").textContent=state.cancelled?"첨부 문서 읽기 중단":holds?
      "첨부 문서 읽기 완료 · 확인할 항목이 있어요.":"첨부 문서 읽기 완료";
  }
  if(plan===null)estimateBox.append(elem("p","가입 세대를 선택하면 PDF 예상 보험금을 계산합니다.","hint"));
  const recognizedSpend=receiptSpend(state.pages);
  const showRaw=()=>{
    if(!recognizedSpend.count)return;
    const detail=elem("details",undefined,"raw-spend");
    detail.append(elem("summary","원본 인쇄 금액 참고"),
      elem("p","영수증에서 읽은 환자 부담 항목 합계 "+won(recognizedSpend.paid),"hint"),
      elem("p",recognizedSpend.count+"쪽의 인쇄 금액 단순 합계로, 보험금 계산에 반영된 진료 건과 다를 수 있습니다.","hint"));
    estimateBox.append(detail);
  };
  if(values.cap.trim()&&amount(values.cap)===null){
    estimateBox.append(elem("p","약제비 · 계약 조건의 잔여 한도를 확인해 주세요.","warning"));
    showRaw();
    return;
  }
  for(const [p,r] of summaries) {
    const block=elem("div",undefined,"estimate");
    const hold=r.unread+r.blocked+r.needsScan+r.needsDistinct;
    const partial=state.running||state.cancelled||hold||state.unopened||unpaired;
    block.append(elem("h3",[
      plans[p],partial?"부분 합계":"전체 합계",r.included?r.included+"건 반영":null,
      hold?"확인 필요 "+hold+"쪽":null,state.unopened?"열지 못한 파일 "+state.unopened+"개":null
    ].filter(Boolean).join(" · "),partial?"summary-state partial":"summary-state"));
    if(r.included){
      block.append(metrics(r.payout,r.paid),elem("p","낸 진료비 합계 "+won(r.paid)+" · "+r.included+"건","hint"));
      if(amount(values.cap)===null)block.append(elem("p","계약 잔여 한도 반영 전 · 기본 예상액은 확인하지 못한 비급여와 전액본인부담금 제외","hint"));
    }else if(!state.running)block.append(elem("p","아직 합산할 수 있는 진료 건이 없습니다.","warning"));
    if(r.readable)block.append(elem("p","금액을 읽은 영수증 "+r.readable+"쪽","hint"));
    if(hold||state.unopened)block.append(elem("p",[
      hold?"확인 필요 "+hold+"쪽":null,state.unopened?"열지 못한 파일 "+state.unopened+"개":null
    ].filter(Boolean).join(" · ")+"은 합계에서 제외했습니다.","warning"));
    if(r.skipped||r.duplicates)block.append(elem("p",[r.skipped?"영수증이 아닌 문서 "+r.skipped+"쪽":null,
      r.duplicates?"동일 페이지 "+r.duplicates+"쪽":null].filter(Boolean).join(" · ")+" 제외","hint"));
    if(p===plan){
      for(const reviewOnly of [true,false]){
        const list=r.rows.filter(row=>reviewOnly?row.reason:row.payout!==undefined);
        if(!list.length)continue;
        const group=elem("details");
        group.append(elem("summary",(reviewOnly?"확인 필요 항목":"진료별 상세보기")+" · "+list.length+"건"));
        for(const row of list){
          const page=row.page, identity=page.identity?JSON.parse(page.identity):[];
          const info=[page.source,identity[0]||"진료일 미확인",identity[1]||"의료기관 미확인",page.values?.visit||row.visit];
          if(row.reason)info.push(row.reason,page.values?.covered?"인식 본인부담금 "+won(Number(page.values.covered)):null);
          else info.push("보장 대상 "+won(row.benefit),"공제 "+won(row.benefit-row.payout),"예상 "+won(row.payout));
          if(row.excludedPrivate)info.push("보장 확인 전 또는 제외 비급여 "+won(row.excludedPrivate));
          if(row.excludedFull)info.push("전액본인부담 제외 "+won(row.excludedFull));
          group.append(elem("p",info.filter(Boolean).join(" · "),"hint"));
        }
        block.append(group);
      }
      if(r.included){
        const copy=button("상담 결과 복사",async()=>{
          try{await navigator.clipboard.writeText([plans[p],partial?"부분 합계":"전체 합계","예상 실손보험금 "+won(r.payout),"환자 부담금 "+won(r.paid),r.included+"건 반영 · 중복 "+r.duplicates+"쪽 · 확인 필요 "+hold+"쪽"].join("\n"));copy.textContent="복사 완료";}
          catch{copy.textContent="복사 권한을 확인해 주세요";}
        });
        block.append(copy);
      }
    }
    estimateBox.append(block);
  }
  showRaw();
  $("pdf-notes").textContent="진료 건별로 공제한 뒤 합산합니다. 입원·통원이나 의료기관이 섞였으면 확인하지 못한 항목에 같은 설정을 적용하지 마세요. 같은 날 같은 의료기관의 중복 가능 건은 자동 합산하지 않습니다.";
}
async function startPdfRollup(files,firstPdf,gate,omittedFiles=[]) {
  if(gate!==pdfGate){await firstPdf?.destroy();return;}
  stop(receipt,true);wipeReceipt();
  renderDocumentControls(receipt,false);
  const state={files,read:0,failed:0,total:0,known:false,duplicates:0,extraDone:0,extraTotal:0,pages:[],running:true,cancelled:false,unopened:omittedFiles.length,fileIssues:omittedFiles.map(f=>f.name+" · 첨부 개수 초과"),controller:new AbortController(),accepted:new Map()};
  pdfRollup=state;
  $("pdf-files").textContent=files.length+"개 파일 · "+files.map(f=>f.name).join(", ");
  let frame=0;
  const progress=()=>{if(!frame)frame=requestAnimationFrame(()=>{frame=0;if(pdfRollup===state)renderReader();});};
  pdfSections.forEach(k=>$(k).hidden=true);
  $("read-status").textContent="같은 진료의 영수증과 세부내역을 대조합니다. 확인할 항목은 가입 세대 아래에 표시됩니다.";
  renderPdfRollup();
  const digests=new Set(),fileHashes=new Set(),deferred=new Map();
  const signal=state.controller.signal;
  const active=()=>pdfRollup===state&&!signal.aborted;
  const limit=pdfPageConcurrency({
    mobile:navigator.userAgentData?.mobile||/Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent)||
      (navigator.platform==="MacIntel"&&navigator.maxTouchPoints>1),
    finePointer:matchMedia("(pointer: fine)").matches,
    cores:navigator.hardwareConcurrency,memory:navigator.deviceMemory,
  });
  // Each lane has its own reusable Tesseract worker and recognition settings.
  const lanes=Array.from({length:limit},()=>ocrSession());
  try {
    for(const [i,file] of files.entries()){
      if(pdfRollup!==state||state.controller.signal.aborted)break;
      let pdf=i===0?firstPdf:null;
      try{
        if(!pdf){
          if(file.size>20000000){state.unopened++;state.fileIssues.push(file.name+" · 파일 크기 초과");continue;}
          pdf=await openFile(file);
        }
        if(!active())break;
        const pageCount=pdf?.numPages??1;
        if(pageCount>60){state.unopened++;state.fileIssues.push(file.name+" · 페이지 수 초과");continue;}
        state.total+=pageCount;
        state.known=i===files.length-1&&!state.unopened;
        progress();
        const fHash=await receiptDigest(file).catch(()=>null);
        if(!active())break;
        if(fHash&&fileHashes.has(fHash)){
          state.pages.push(...Array.from({length:pageCount},()=>({kind:"duplicate"})));
          state.duplicates+=pageCount; progress();continue;
        }
        if(fHash)fileHashes.add(fHash);
        await readPagesInOrder(Array.from({length:pageCount},(_,i)=>i+1),lanes,active,
          (n,ocr)=>readDocument(file,pdf,n,0,signal,()=>{},pixelDigest,ocr,"defer"),
          (n,{value:r,failed})=>{
            try{
              if(failed)state.pages.push({kind:"unread"});
              else if(r.digest&&digests.has(r.digest))state.pages.push({kind:"duplicate"});
              else{
                if(r.digest)digests.add(r.digest);
                const c=r.documentKind==="itemized"||isItemized(r.text)?itemizedPage(r.text,r.scanned):r.documentKind?{kind:r.documentKind}:pageCandidate(r.text);
                if(r.needsItemizedRead){
                  if(!deferred.has(file))deferred.set(file,[]);
                  deferred.get(file).push({n,id:state.pages.length});
                }
                state.pages.push({...c,scanned:r.scanned});
              }
            }catch{state.pages.push({kind:"unread"});}
            const page=state.pages.at(-1);
            page.source=file.name+" · "+n+"쪽";
            if(!failed&&page.kind==="unread")state.failed++;
            if(page.kind==="duplicate")state.duplicates++;
            progress();
          },(_page,outcome)=>{state.read++;if(outcome.failed)state.failed++;progress();});
      }catch{if(!state.controller.signal.aborted){state.unopened++;state.fileIssues.push(file.name+" · 문서 열기 또는 읽기 실패");}}
      finally{await pdf?.destroy().catch(()=>{});}
    }
    if(deferred.size&&canUseItemizedEvidence(state.pages)&&!state.controller.signal.aborted&&pdfRollup===state){
      state.matching=true;state.extraTotal=[...deferred.values()].reduce((sum,r)=>sum+r.length,0);renderReader();
      for(const [file,requests] of deferred){
        if(pdfRollup!==state||state.controller.signal.aborted)break;
        let pdf;
        try{
          pdf=await openFile(file);
          await readPagesInOrder(requests,lanes,active,
            ({n},ocr)=>readDocument(file,pdf,n,0,signal,()=>{},pixelDigest,ocr,"read"),
            ({id,n},{value,failed})=>{
              try{state.pages[id]=failed?{kind:"unread"}:itemizedPage(value.text,true);}
              catch{state.pages[id]={kind:"unread"};}
              state.pages[id].source=file.name+" · "+n+"쪽";
            },()=>{state.extraDone++;progress();});
        }catch{
          if(pdfRollup===state&&!state.controller.signal.aborted){
            for(const {id,n} of requests)state.pages[id]={kind:"unread",source:file.name+" · "+n+"쪽"};
          }
        }finally{await pdf?.destroy().catch(()=>{});}
      }
    }
  } finally {
    cancelAnimationFrame(frame);
    lanes.forEach(closeOcr);
    if(pdfRollup===state){state.running=false;state.cancelled=state.controller.signal.aborted;renderPdfRollup();}
  }
}
async function intakeFiles(files) {
  endPdfRollup();
  const gate=pdfGate;
  if(!files.length){renderReader();return;}
  intakeGate=gate;renderReader();
  try{
    if($("combined-documents").checked||files.every(f=>/\.pdf$/i.test(f.name))){
      const selected=files.slice(0,fileLimit);
      await startPdfRollup(selected,null,gate,files.slice(selected.length));
      return;
    }
    if(gate===pdfGate)await queueReceipts(files);
  }finally{if(intakeGate===gate)intakeGate=null;renderReader();}
}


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
const getMissing = p => missingForVisit(p, values);
function eligibleDetails() {
  const rowsValid = confirmed && rows.length > 0 && rows.every(r => amount(r.won) !== null && r.name.trim())
    && rows.reduce((n, r) => n + amount(r.won), 0) === amount(values.private);
  const subtotal = key => rowsValid ? rows.filter(r => r.classification === key).reduce((n,r)=>n+amount(r.won),0) : 0;
  return { rowsValid, eligible: subtotal("include"), pending: subtotal("pending") };
}
function metrics(payout,paid) {
  const box=elem("div",undefined,"metrics");
  for(const [label,value] of [["예상 보험금",payout],["예상 최종 환자 부담액",paid-payout]]) {
    const m=elem("p",label,label==="예상 보험금"?"metric payout":"metric patient");
    m.append(elem("strong",won(value)));box.append(m);
  }
  return box;
}
function renderResult() {
  if(pdfRollup){renderPdfRollup();return;}
  renderReader();
  requirement($("generation-title"),plan===null&&!receipt.loading&&Object.keys(fields).some(k=>values[k]!=="")?"필수 선택":"",true);
  renderBatch();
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
  const primaryMissing=new Set(getMissing(plan));
  for(const k of requested){
    const input=needs.querySelector("[data-field='"+k+"']");
    const required=primaryMissing.has(k);
    requirement(input.parentElement,input.tagName==="SELECT"?(required?"필수 선택":"추가 선택"):(required?"필수 입력":"추가 입력"),required);
  }
  if(requested.length) missing.prepend(elem("p","계산에 필요한 값만 확인해 주세요.","warning"));
  if(scanned && !approvedScan && !getMissing(plan).length) {
    const confirm=button("스캔에서 읽은 금액 확인",()=>{approvedScan=true;renderResult();});
    requirement(confirm,"필수 확인",true);
    const block=elem("div");
    for(const [k,v] of Object.entries(fields)) if(amount(values[k])!==null) block.append(elem("p",v+" "+won(amount(values[k])),"hint"));
    missing.append(elem("p","스캔 인식값을 원본과 대조해 주세요.","warning"),block,confirm);
    return;
  }
  if(scanned&&!approvedScan) return;
  const val = k=>amount(values[k]);
  const {rowsValid, eligible, pending}=eligibleDetails();
  for(const p of allPlans) {
    const box=elem("div",undefined,"estimate");
    box.append(elem("h3",plans[p]+(p===plan?" · 가입 세대":" · 비교")));
    if(getMissing(p).length) {if(p!==plan){box.append(elem("p","필요한 값을 확인하면 계산됩니다.","hint"));out.append(box);}continue;}
    const {payout,paid}=estimateVisit(p, values, eligible);
    if(payout===undefined) {
      box.append(elem("p","이 진료·약제비의 공제 조건은 가입 약관 확인이 필요합니다.","warning"));out.append(box);continue;
    }
    box.append(metrics(payout,paid));
    if(val("cap")===null)box.append(elem("p","계약 잔여 한도 반영 전 금액","hint"));
    if(val("full")>0||val("private")>eligible) box.append(elem("p","전액본인부담금과 보장 여부를 확인하지 못한 비급여는 기본 예상액에서 제외했습니다.","hint"));
    if(pending) {
      const {payout:hypothetical}=estimateVisit(p, values, eligible+pending);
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
  $("distinct-visit").checked=false;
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
      if(found.conflict){
        for(const key of Object.keys(fields))values[key]="";
        live(found.conflict+" · 원본 금액을 확인해 주세요.");$("edit").open=true;renderOptions();return;
      }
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
function visitNotice(text) { $("visit-status").textContent = text; }
function clearBatch() {
  batchEpoch++;
  queued.splice(0);
  saved.splice(0);
  currentSource = null;
  omitted = counter = 0;
  explicitBatch = false;
  $("receipt").disabled = false;
  $("shared-cap").value = "";
  visitNotice("");
  renderBatchFiles();
}
async function openQueued(source) {
  currentSource = source;
  visitNotice("");
  renderBatchFiles();
  await selectFile(source.file, receipt, false);
  if (currentSource === source && receipt.file === source.file) {
    source.pageCount = receipt.pdf?.numPages ?? 1;
  }
  renderBatch();
}
function renderBatchFiles() {
  const panel = $("receipt-batch"), holder = $("receipt-pick");
  panel.hidden = !explicitBatch && queued.length < 2;
  holder.replaceChildren();
  if (panel.hidden || !queued.length) return;
  const label = elem("label", "확인할 영수증 파일");
  const select = elem("select");
  const empty=elem("option","파일 선택"); empty.value=""; select.append(empty);
  for (const source of queued) {
    const option = elem("option", "파일 " + source.id);
    option.value = String(source.id); select.append(option);
  }
  select.value = String(currentSource?.id ?? "");
  select.onchange = () => {
    const source = queued.find(x => String(x.id) === select.value);
    if (source) void openQueued(source);
  };
  label.append(select); holder.append(label);
}
async function queueReceipts(files) {
  if (!files.length) return;
  const mark = ++batchEpoch;
  explicitBatch ||= files.length > 1;
  if (files.length > 1) $("visits").open = true;
  let first = null, duplicates = 0, skipped = 0, hashFailures = 0;
  $("receipt").disabled = true;
  try {
    for (const file of files) {
      if (file.size > 20_000_000 || queued.length >= fileLimit) {skipped++;continue;}
      const hash = await receiptDigest(file).catch(() => null);
      if (mark !== batchEpoch) return;
      if (!hash) hashFailures++;
      const already = hash && queued.find(x => x.hash === hash);
      if (already) { duplicates++; first ??= already; continue; }
      const source = {file, hash, id: ++counter, pageCount: 0};
      queued.push(source); first ??= source;
    }
    omitted += skipped;
    if (first) await openQueued(first);
    if (mark !== batchEpoch) return;
    const notes = [];
    if (duplicates) notes.push("내용이 같은 파일 " + duplicates + "개는 다시 추가하지 않았습니다.");
    if (skipped) notes.push("크기·파일 수 한도로 " + skipped + "개를 열지 못했습니다. 최대 12개, 파일당 20MB입니다.");
    if (hashFailures) notes.push("이 환경에서는 일부 파일의 중복 확인을 못 해서 그 파일의 합산 추가를 보류합니다.");
    if (notes.length) {$("visits").open = true;visitNotice(notes.join(" "));}
    renderBatchFiles();renderBatch();
  } finally {
    if (mark === batchEpoch) $("receipt").disabled = false;
  }
}
function renderBatch() {
  const list = $("visit-list"), totals = $("visit-totals");
  list.replaceChildren(); totals.replaceChildren();
  const usedFiles = new Set(saved.map(x => x.sourceId).filter(Boolean));
  const unverified = queued.filter(x=>!usedFiles.has(x.id)).length + omitted;
  const multiPage = queued.some(x => usedFiles.has(x.id) && x.pageCount > 1);
  if (unverified) list.append(elem("p", "합산에 아직 반영되지 않은 파일 " + unverified + "개", "warning"));
  if (multiPage) list.append(elem("p", "여러 쪽 PDF는 직접 추가한 페이지의 진료 건만 포함됩니다.", "hint"));
  if (!saved.length) {list.append(elem("p","추가한 진료 건이 없습니다.","hint"));return;}
  const capText = $("shared-cap").value.trim(), cap = amount(capText);
  const primary = plan === null ? null : summarizeVisits(plan, saved, cap);
  for (const [index, item] of saved.entries()) {
    const box=elem("div",undefined,"grid");
    const label="진료 " + item.id + (item.sourceId ? " · 파일 "+item.sourceId+" / "+item.page+"쪽" : " · 직접 입력");
    const one = primary?.rows[index] ?? {};
    box.append(elem("p",label+(one.payout===undefined?" · 금액 또는 약관 확인 필요":" · 예상 "+won(one.payout)),"hint"),
      button("진료 "+item.id+" 삭제",()=>{saved.splice(saved.indexOf(item),1);visitNotice("합산 대상에서 삭제했습니다.");renderBatch();}));
    list.append(box);
  }
  if(plan===null){totals.append(elem("p","가입 세대를 선택해 주세요.","hint"));return;}
  if(capText && cap===null){totals.append(elem("p","전체 잔여 한도를 숫자로 확인해 주세요.","warning"));return;}
  for(const p of [plan,...compare]){
    const calc = p === plan ? primary : summarizeVisits(p, saved, cap);
    const block=elem("div",undefined,"estimate");
    const partial=unverified>0 || multiPage || calc.count<saved.length;
    block.append(elem("h3",plans[p]+(partial?" · 확인한 진료 건만 합산":" · 추가한 진료 건 합계")));
    if(!calc.count) block.append(elem("p","계산할 수 있는 진료 건이 없습니다.","warning"));
    else {
      block.append(metrics(calc.payout,calc.paid));
      block.append(elem("p","환자가 낸 진료비 합계 " + won(calc.paid), "hint"));
      block.append(elem("p",calc.count+"건 · 진료 건별로 공제한 뒤 합산한 예상액입니다."+(!capText?" 전체 계약 잔여 한도는 반영하지 않았습니다.":""),"hint"));
    }
    if(calc.count<saved.length)block.append(elem("p","금액이나 약관을 확인할 수 없는 진료 건은 합계에서 빠졌습니다.","warning"));
    totals.append(block);
  }
}
$("shared-cap").oninput=renderBatch;
$("manual-visit").onclick=()=>{
  batchEpoch++;
  currentSource=null;
  $("receipt").disabled=false;
  $("receipt").value="";
  explicitBatch ||= queued.length>0;
  renderBatchFiles();
  void selectFile(null,receipt,false);
  $("edit").open=true;
  visitNotice("이전 합산 건은 유지됩니다. 새 진료 건의 금액을 입력해 주세요.");
};
$("save-visit").onclick=()=>{
  if(receipt.loading){visitNotice("영수증을 읽는 중입니다.");return;}
  if(plan===null){visitNotice("먼저 가입 세대를 선택해 주세요.");return;}
  const {eligible}=eligibleDetails();
  if(estimateVisit(plan,values,eligible).payout===undefined || (scanned&&!approvedScan)){
    visitNotice("인식값과 필요한 금액·약관을 위 결과에서 확인해 주세요.");return;
  }
  if(currentSource && (!currentSource.hash || receipt.file!==currentSource.file)){
    visitNotice("파일을 열거나 중복 확인을 완료하지 못했습니다. 파일 선택을 비우고 직접 입력할 수 있습니다.");return;
  }
  const page=receipt.n;
  const key=currentSource ? currentSource.hash+":"+page : null;
  if(key && saved.some(x=>x.key===key)){
    visitNotice("이 파일의 같은 페이지는 이미 추가했습니다. 기존 진료 건을 삭제한 뒤 다시 추가할 수 있어요.");return;
  }
  if(!$("distinct-visit").checked){visitNotice("별개의 진료 건인지 확인하고 체크해 주세요.");return;}
  if(saved.length>=30){visitNotice("한 상담에서는 진료 건을 최대 30개까지 합산할 수 있습니다.");return;}
  saved.push({id:(saved.at(-1)?.id??0)+1,sourceId:currentSource?.id,page,key,values:{...values},eligible});
  $("distinct-visit").checked=false;
  visitNotice("계산을 확인한 진료 건을 합산에 추가했습니다.");
  renderBatch();
};
const receiptInput=$("receipt"), dropArea=$("receipt-drop"), dropStatus=$("drop-status");
const isFileDrag=event=>Array.from(event.dataTransfer?.types??[]).includes("Files");
let dragDepth=0;
function clearDrag(){
  dragDepth=0;
  dropArea.classList.remove("is-dragging");
}
dropArea.addEventListener("dragenter",event=>{
  if(!isFileDrag(event))return;
  event.preventDefault();
  dragDepth++;
  if(!receiptInput.disabled)dropArea.classList.add("is-dragging");
});
dropArea.addEventListener("dragover",event=>{
  if(!isFileDrag(event))return;
  event.preventDefault();
  event.dataTransfer.dropEffect=receiptInput.disabled?"none":"copy";
});
dropArea.addEventListener("dragleave",()=>{
  dragDepth=Math.max(0,dragDepth-1);
  if(!dragDepth)clearDrag();
});
dropArea.addEventListener("drop",event=>{
  if(!isFileDrag(event))return;
  event.preventDefault();
  clearDrag();
  if(receiptInput.disabled){
    dropStatus.textContent="첨부 준비가 끝난 뒤 다시 놓아 주세요.";
    return;
  }
  const files=Array.from(event.dataTransfer.files);
  if(!files.length||files.some(file=>!(/\.(pdf|png|jpe?g)$/i.test(file.name)||/^(application\/pdf|image\/(png|jpeg))$/i.test(file.type)))){
    dropStatus.textContent="PDF, PNG, JPG 파일만 첨부할 수 있어요.";
    return;
  }
  dropStatus.textContent="";
  receiptInput.files=event.dataTransfer.files;
  void intakeFiles(files);
});
// A misplaced file drop must not replace the calculator tab with a document.
document.addEventListener("dragover",event=>{if(isFileDrag(event)&&!dropArea.contains(event.target)&&event.target!==$("detail-file"))event.preventDefault();});
document.addEventListener("drop",event=>{
  if(!isFileDrag(event)||event.target===$("detail-file"))return;
  event.preventDefault();
  clearDrag();
});
receiptInput.onchange=()=>{
  dropStatus.textContent="";
  void intakeFiles(Array.from(receiptInput.files));
};
$("pdf-cancel").onclick=()=>pdfRollup?.controller.abort();
$("pdf-distinct").onchange=$("pdf-scan-confirm").onchange=renderPdfRollup;
$("pdf-manual").onclick=()=>{
  const file=pdfRollup?.files.length===1?pdfRollup.files[0]:null;
  endPdfRollup();$("receipt").value="";$("read-status").textContent="";
  if(file)void queueReceipts([file]);
  $("edit").open=true;renderResult();
};
$("detail-file").onchange=()=>void selectFile($("detail-file").files[0],detail,true);
$("detail-agreed").onchange=()=>{confirmed=$("detail-agreed").checked;renderResult();};
$("add-row").onclick=()=>{rows.push({name:"",won:"",classification:"pending"});unconfirm();renderRows();renderResult();};
$("reset").onclick=()=>{
  endPdfRollup();stop(receipt,true);wipeReceipt();plan=null;compare.clear();
  clearBatch();clearDrag();dropStatus.textContent="";$("combined-documents").checked=false;
  $("receipt").value="";$("read-status").textContent="";
  document.querySelectorAll("details").forEach(el=>{el.open=false;});
  renderDocumentControls(receipt,false);renderOptions();renderPlans();renderResult();$("receipt").focus();
};
window.addEventListener("pagehide",()=>{pdfRollup?.controller.abort();stop(receipt,true);stop(detail,true);});
renderPlans();renderOptions();renderResult();
$("receipt").disabled=$("detail-file").disabled=false;
