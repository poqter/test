import {connect,restore,prepare,decision,remember,resetClassification,clearDictionaryView} from "./dictionary.mjs";
import {catalog} from "./catalog.mjs";
import {unit,scopes,conditionNames} from "./model.mjs";
// Reading PDF grids, worksheets and scanned pages is only needed after
// selecting a file. Native module caching shares one load within this tab.
const readers=()=>import("./documents.mjs");
import {money,won,man,sumText,num,norm,issues,eligible,classify,origin,plan,compare,lines,recalc,subtotal,selected,delta,renewal,CAUTION,TERMS,UNKNOWN,EMPTY,FAIL} from "./model.mjs";
const $=id=>document.getElementById(id);
function el(tag,txt,cls){
  const e=document.createElement(tag);
  if(txt!=null)e.textContent=txt;
  if(cls)e.className=cls;
  return e;
}
function box(...children){const div=el("div",null,"pair");div.append(...children);return div;}
function post(type,extras){
  if(parent!==window)parent.postMessage({isStreamlitMessage:true,type,...extras},location.origin);
}
let height;
function resize(){
  const h=Math.ceil(document.body.getBoundingClientRect().height)+4;
  if(h!==height){height=h;post("streamlit:setFrameHeight",{height:h});}
}
post("streamlit:componentReady",{apiVersion:1});
new ResizeObserver(resize).observe(document.body);
window.addEventListener("message",e=>{if(e.source===parent&&e.origin===location.origin&&e.data?.type==="streamlit:render"){
  connect(e.data.args?.rule_scope,()=>rows,render);
  resize();
}});
let rows=[],warnings=[],notes=[],serial=0,mode="all",controller=null,busy=false;
const bases=new Map(),folded=new Set();
let model=compare([]),shown=[];
let exportTimer;
function clearExport(){
  const a=$("again");
  clearTimeout(exportTimer);
  if(a.hasAttribute("href"))URL.revokeObjectURL(a.href);
  a.removeAttribute("href");a.hidden=true;a.textContent="";
}
$("result").addEventListener("input",clearExport);
$("result").addEventListener("change",clearExport);
window.addEventListener("pagehide",clearExport);
function showNotes(){
  $("notes").hidden=!notes.length;
  $("skipTitle").textContent="목록 외 안내·빈 페이지 "+notes.reduce((n,x)=>n+x.pages.length,0)+"쪽 · 전체 이미지 인식 생략";
  $("skipPages").replaceChildren(...notes.map(x=>el("li",x.file+" · "+x.pages.join(", ")+"쪽")));
}
// A bounded view of source values. Global ranking and plan selection stay
// disabled until all attachments have settled, including any deferred OCR.
function earlyView(){
  const groups=new Map(),plans=new Map();
  let count=0,frame,closed=false;
  function draw(){
    frame=null;
    const cols=[...plans.keys()];
    const head=el("tr");
    head.append(el("th","보장 항목"));
    for(const k of cols)head.append(el("th",plans.get(k)));
    $("peekHead").replaceChildren(head);
    $("early").style.minWidth=(185+cols.length*210)+"px";
    const body=document.createDocumentFragment();
    const visible=[...groups.values()].sort((a,b)=>b.by.size-a.by.size).slice(0,20);
    for(const g of visible){
      const tr=el("tr");
      tr.append(el("td",g.title));
      for(const k of cols){
        const list=g.by.get(k);
        if(!list){tr.append(el("td","—","absent"));continue;}
        const r=list[0],td=tr.insertCell();
        td.append(el("span",r.name,"raw"),box(el("small",man(r.amount)),el("b",won(r.premium))),
          el("small",(r.source.page?r.source.page+"쪽":r.source.sheet)+(list.length>1?" · 외 "+(list.length-1)+"건":"")));
      }
      body.append(tr);
    }
    $("peekRows").replaceChildren(body);
    $("found").textContent="원문 "+count+"건 · "+plans.size+"개 설계 확인 중"+(groups.size>20?" · 20개 항목 먼저 표시":"");
    $("preview").hidden=false;
  }
  return {
    add(batch){
      if(closed)return;
      for(const r of batch){
        const k=plan(r),a=classify(r);count++;
        if(!plans.has(k))plans.set(k,r.company+" · "+(r.source.fileId+1));
        if(!groups.has(a.key))groups.set(a.key,{title:a.name,by:new Map()});
        const g=groups.get(a.key);
        if(!g.by.has(k))g.by.set(k,[]);
        g.by.get(k).push(r);
      }
      if(batch.length&&!frame)frame=requestAnimationFrame(draw);
    },
    close(){
      closed=true;cancelAnimationFrame(frame);$("preview").hidden=true;
      $("peekRows").replaceChildren();$("peekHead").replaceChildren();$("found").textContent="";
    }
  };
}
function lock(flag){
  busy=flag;
  for(const id of ["add","browse","clear","excel","pdf"])$(id).disabled=flag;
  $("result").inert=flag;
  $("cancel").hidden=!controller;
}
async function load(files){
  if(!files.length||busy)return;
  clearExport();
  controller=new AbortController();lock(true);
  $("drop").hidden=true;
  const preview=earlyView();
  try{
    const {importFiles}=await readers();
    controller.signal.throwIfAborted();
    const result=await importFiles(files,serial,controller.signal,(i,n,total,stage)=>{
      $("status").textContent="자료 "+i+" / "+files.length+"　·　"+n+" / "+total+"쪽　·　"+stage;
    },preview.add);
    controller.signal.throwIfAborted();
    await restore(result.rows);
    controller.signal.throwIfAborted();
    serial+=files.length;
    for(const r of result.rows){r.id=rows.length+1;rows.push(r);}
    warnings.push(...result.warnings);
    notes.push(...result.notes);
    if(!result.rows.length&&result.notes.length&&!result.warnings.length)warnings.push("특약 표를 찾지 못했습니다. 가입금액과 보험료가 있는 자료를 확인해 주세요.");
    $("category").value=$("query").value="";mode="all";
    $("status").textContent=result.rows.length+"개 항목을 추가했습니다.";
    render();
  }catch{$("status").textContent=controller.signal.aborted?"이번 첨부를 중지했습니다.":"자료를 처리하지 못했습니다. 형식과 암호 설정을 확인해 주세요.";}
  finally{
    preview.close();
    $("drop").hidden=!!rows.length;controller=null;lock(false);$("pdf").disabled=!toPrint().length;
  }
}
$("files").onchange=e=>{const files=[...e.target.files];e.target.value="";void load(files);};
$("add").onclick=$("browse").onclick=()=>$("files").click();
document.addEventListener("dragover",e=>{e.preventDefault();document.body.classList.add("drag");});
document.addEventListener("dragleave",()=>document.body.classList.remove("drag"));
document.addEventListener("drop",e=>{
  e.preventDefault();document.body.classList.remove("drag");void load([...e.dataTransfer.files]);
});
$("cancel").onclick=()=>controller?.abort();
$("clear").onclick=()=>{
  if(rows.length&&!window.confirm("이 화면의 첨부 자료와 조합 선택을 모두 비울까요?"))return;
  clearDictionaryView();$("range").value="current";
  $("facts").replaceChildren();
  rows=[];warnings=[];notes=[];bases.clear();folded.clear();mode="all";serial=0;
  $("query").value=$("status").textContent="";$("correction").reset();
  $("verbatim").replaceChildren();$("fields").replaceChildren();$("origin").textContent="";
  $("correction").onsubmit=null;render();
};
let previewURL;
$("editor").addEventListener("close",()=>{
  if(previewURL)URL.revokeObjectURL(previewURL);
  previewURL=null;$("snippet").removeAttribute("src");
  $("correction").onsubmit=null;
});
function edit(r){
  const fields=$("fields"),v=r.original;
  fields.replaceChildren();$("batch").checked=false;$("invalid").textContent="";
  $("origin").textContent=[r.source.localName,origin(r)].filter(Boolean).join(" · ");
  $("verbatim").textContent=[r.source.ocr?"OCR 판독값":"원본",v.parent,v.name,v.company,v.product,v.amount||EMPTY,v.premium||EMPTY,v.pay,v.term,v.renew||UNKNOWN,v.condition].filter(Boolean).join("  ·  ");
  $("snippet").hidden=!r.snippet;
  if(r.snippet){
    previewURL=URL.createObjectURL(r.snippet);
    $("snippet").src=previewURL;
  }
  const inputs={},initial=classify(r);
  for(const [k,title,value,wide] of [
    ["company","보험사",r.company],["product","상품명·버전",r.product],
    ["name","특약명",r.name,true],["group","보장군",initial.group],["axis","표준 비교 항목",catalog.get(initial.axis)?.name||initial.custom],
    ["condition","지급조건",r.condition,true],
    ["amount","가입금액 (원)",r.amount],["premium","보험료 (원)",r.premium],
    ["pay","납입기간",r.pay],["term","보장기간",r.term],
    ["renew","갱신 여부·주기",r.renew],["frequency","납입주기",r.frequency||UNKNOWN]]){
    const label=el("label",title,wide?"wide":""),input=el("input");
    input.value=value??"";input.name=k;input.maxLength=1024;inputs[k]=input;label.append(input);fields.append(label);
  }
  const original=prepare(r,inputs);
  $("back").onclick=()=>$("editor").close();
  $("correction").onsubmit=async e=>{
    e.preventDefault();
    const a=Object.fromEntries(Object.entries(inputs).map(([k,input])=>[k,input.value.trim()]));
    for(const k of ["amount","premium"]){
      const n=money(a[k]);
      if(n===FAIL&&a[k]!==FAIL){$("invalid").textContent="금액 또는 상태를 다시 확인해 주세요.";inputs[k].focus();return;}
      a[k]=n;
    }
    if(!a.name){$("invalid").textContent="특약명을 입력해 주세요.";return;}
    const scope=plan(r),changed=a.name!==r.name;
    let mapping;
    try{mapping=decision(a,original,r);}
    catch(err){$("invalid").textContent=err.message;return;}
    delete a.group;delete a.axis;
    a.company||=UNKNOWN;a.product||=UNKNOWN;a.pay||=EMPTY;a.term||=EMPTY;
    a.frequency||=UNKNOWN;a.renew=renewal(a.renew);
    a.monthly=/^(월납|월|매월|1개월|월납입|monthly)$/i.test(norm(a.frequency))&&!/일시납|연납/.test(a.pay);
    if($("batch").checked)for(const other of rows){
      if(other.source.fileId===r.source.fileId&&plan(other)===scope){
        resetClassification(other,a);
        other.company=a.company;other.product=a.product;
        other.frequency=a.frequency;other.monthly=a.monthly&&!/일시납|연납/.test(other.pay);
        if(!eligible(other))other.selected=false;
      }
    }
    if(a.condition!==r.condition){r.facts={};r.notes=a.condition;}
    resetClassification(r,a);
    Object.assign(r,a,{reviewed:true});
    if(mapping!==undefined){
      $("correction").inert=true;
      try{await remember(r,mapping);}finally{$("correction").inert=false;}
    }
    if(changed)r.label="";
    if(!eligible(r))r.selected=false;
    $("editor").close();render();
  };
  $("editor").showModal();
}
function paint(cell,c,g) {
  cell.replaceChildren();
  if(!c){cell.className="absent";cell.textContent="자료 없음";return;}
  const {r,p,value,width,low}=c;
  cell.className="p"+(p.index%3)+(r.selected?" pickOn":"");
  const actual=box(el("small","원안 "+man(r.amount)),el("b",won(r.premium)));
  const converted=box(el("span",delta(c),"delta"),el("strong",num(value)?won(value):"—","scaled"+(low?" low":"")));
  const track=el("div",null,"bar"),bar=el("i");bar.style.width=width+"%";track.append(bar);
  const terms=el("small",[r.pay,r.term,r.renew].join(" / "),g.different?"diff":r.renew===UNKNOWN?"unknown":"");
  const notes=issues(r),actions=el("div",null,"pick");
  const label=el("label"),input=el("input");
  input.type="checkbox";input.checked=!!r.selected;input.disabled=!eligible(r);
  input.setAttribute("aria-label",r.company+" "+r.name+" 선택");
  input.onchange=()=>{
    r.selected=input.checked;cell.classList.toggle("pickOn",input.checked);
    if(mode==="design")renderTable();else totals();
  };
  label.append(input,!r.monthly?"주기 확인":"선택");
  const info=el("button",notes.length?"확인 필요 · 수정":"원문 · 수정");
  info.title=[r.name,r.condition,...notes].filter(Boolean).join(" / ");
  info.onclick=()=>edit(r);actions.append(label,info);
  if(r.noSeparatePrice)terms.append(el("em"," · 개별 보험료 미기재"));
  if(r.sharedPrice)terms.append(el("em"," · 묶음 보험료"));
  const raw=el("span",r.name,"raw");
  if(r.mapping)raw.append(el("em",r.recalled?" · 내 사전":" · 직접 지정"));
  cell.append(raw,actual,converted,track,terms);
  if(c.evidence)cell.append(el("small",c.evidence,"evidence"));
  if(c.strengths.length)cell.append(el("small",c.strengths.join(" · "),"strength"));
  if(g.different||r.condition){
    const detail=el("details"),summary=el("summary",r.condition||r.label||"지급조건 원문","diff");
    detail.append(summary,el("small",[r.condition||"지급조건 미확인",...notes,origin(r)].join(" · ")));cell.append(detail);
  }
  cell.append(actions);
}
function totals(){
  const picks=selected(rows);
  const total=el("strong","선택 "+picks.length+"건　"+won(subtotal(picks).sum));
  total.id="chosen";
  const by=model.plans.filter(p=>selected(p.rows).length).map(p=>p.company+" "+won(subtotal(selected(p.rows)).sum));
  $("picked").replaceChildren(box(total,el("span",by.join("　·　"))),el("small",TERMS));
}
function filtered(view,query="",category=""){
  const visible=model.groups.filter(g=>{
    if(category&&category!==g.group)return false;
    if(Object.hasOwn(scopes,view)&&view!==g.scope)return false;
    if(view==="check"&&!g.unclear)return false;
    return !query||g.cells.some(({r})=>norm([g.name,g.group,g.section,r.parent,r.name,r.original?.name,r.label,r.company,r.product,r.condition].join(" ")).toLowerCase().includes(query));
  });
  if(view!=="design")return visible;
  return visible.map(g=>recalc({...g,cells:g.cells.filter(c=>c.r.selected).map(c=>({...c}))})).filter(g=>g.cells.length);
}
const toPrint=()=>$("range").value==="current"?shown:filtered($("range").value);
$("range").onchange=()=>{$("pdf").disabled=!toPrint().length;};
$("basis").onchange=()=>{$("grid").scrollTop=0;render();};
$("done").onclick=()=>$("detail").close();
$("detail").onclose=()=>$("facts").replaceChildren();
function inspect(g){
  const panel=$("facts");panel.replaceChildren();panel.scrollLeft=0;
  const peers=[g,...model.groups.filter(h=>h.key!==g.key&&h.group===g.group)];
  for(const h of peers)for(const {r,p,times,strengths} of h.cells){
    const card=el("article",null,"p"+p.index%3);
    card.append(el("small",p.company+" · "+p.product),el("h3",h.name),el("b",r.original.name));
    for(const [title,value] of [
      ["항목별 비교",strengths.join(" · ")||"우위 표시 없음"],
      ["명시된 지급 횟수",times.text||"미확인"],
      ["판별",h.scopeText+" · "+classify(r).via+" · "+h.judgment],["가입금액 / 보험료",man(r.amount)+" / "+won(r.premium)],
      ...(r.parent?[["상위담보",r.parent]]:[]),["기재된 지급조건",r.condition||UNKNOWN],
      ...Object.entries(conditionNames).filter(([k])=>!["tier","schedule"].includes(k)||h.group==="종수술").map(([k,label])=>[label,r.facts?.[k]||UNKNOWN]),
      ["납입 / 기간 / 갱신",[r.pay,r.term,r.renew].join(" / ")],
      ["차이",h.differences.join(" · ")||"약관 동일 여부 미확인"],["출처",origin(r)]
    ]){
      const line=el("div",null,"field");line.append(el("small",title),el("p",value));card.append(line);
    }
    panel.append(card);
  }
  $("detail").showModal();
}
function renderTable(){
  totals();
  const grid=$("grid"),query=norm($("query").value).toLowerCase();
  const {plans}=model;
  shown=filtered(mode,query,$("category").value);
  $("coverageCount").textContent="표시 "+shown.length+"개 비교 항목 · 원문 "+shown.reduce((n,g)=>n+g.cells.length,0)+"건 / 전체 "+rows.length+"건"+(model.unidentified?" · 식별이 어려운 "+model.unidentified+"건은 공통 판별에서 제외":"");
  $("pdf").disabled=!toPrint().length;
  $("foldAll").hidden=!shown.length;
  $("foldAll").onclick=null;
  if(!shown.length){grid.replaceChildren(el("p",mode==="design"?"전체 탭에서 원하는 특약을 선택해 주세요.":"표시할 항목이 없습니다."));return;}
  const table=el("table"),head=table.createTHead().insertRow();
  table.style.minWidth=165+plans.length*224+"px";
  head.append(el("th","보장 항목 / 환산 기준금액"));
  for(const p of plans)head.append(el("th",p.company+" · "+(p.index+1),"p"+p.index%3));
  const body=table.createTBody();
  // Collapse affects visibility only. Prices, selection and export ranges
  // keep their original model. Search results open without losing fold state.
  const sections=new Map();
  const sync=()=>{$("foldAll").textContent=[...sections.values()].some(x=>x.open)?"전체 접기":"전체 펼치기";};
  for(const g of shown){
    const key=JSON.stringify([g.group,g.section]);
    if(!sections.has(key)){
      const tr=body.insertRow(),heading=el("th"),toggle=el("button",null,"fold");
      const count=el("small"),block={rows:[],size:0,changed:0};
      tr.className="foldHead";heading.colSpan=plans.length+1;
      toggle.append(el("span",g.section),count);heading.append(toggle);tr.append(heading);
      block.set=open=>{
        block.open=open;toggle.setAttribute("aria-expanded",String(open));
        for(const row of block.rows)row.hidden=!open;
        if(!query){if(open)folded.delete(key);else folded.add(key);}
      };
      block.set(!!query||!folded.has(key));
      toggle.onclick=()=>{block.set(!block.open);sync();};
      block.count=count;sections.set(key,block);
    }
    const block=sections.get(key);
    block.size++;if(g.judgment==="범위 차이")block.changed++;
    block.count.textContent=block.size+"개 항목"+(block.changed?" · 범위 차이 "+block.changed:"");
    const bindings=[],inputs=[];
    for(const band of lines(g,plans)){
      const tr=body.insertRow(),first=tr.insertCell();
      tr.className="benefit";tr.hidden=!block.open;block.rows.push(tr);
      first.append(el("span",g.scopeText,"scope "+g.scope),el("small",g.group),el("strong",g.name));
      const label=el("label","기준 ","base"),input=el("input");
      input.value=String(g.base);input.inputMode="decimal";input.setAttribute("aria-label",g.name+" 기준 만원");
      input.maxLength=14;inputs.push(input);
      input.oninput=()=>{
        const amount=money(input.value,10000);
        const valid=num(amount)&&amount>0;
        input.setCustomValidity(valid?"":"0보다 큰 금액을 입력해 주세요.");
        input.setAttribute("aria-invalid",String(!valid));
        if(!valid)return;
        bases.set(g.key,amount/10000);
        for(const x of inputs)if(x!==input)x.value=String(amount/10000);
        const original=model.groups.find(x=>x.key===g.key);
        original.base=g.base=amount/10000;recalc(original);
        if(g!==original)recalc(g);
        renderStats();
        for(const [cell,c] of bindings)paint(cell,c,g);
      };
      input.onblur=()=>{input.value=String(g.base);input.setCustomValidity("");input.removeAttribute("aria-invalid");};
      label.append(input," 만원");first.append(label);
      if(g.different)first.append(el("small",g.differenceLabel+(g.nameOnly?"":" · "+g.differences.slice(0,3).join(" / ")),"diff"));
      if(g.cells.length>1)first.append(el("small",g.judgment,"judgment "+(g.judgment==="동일 조건"?"equal":"")));
      const show=el("button","유사 담보 대조","peek");show.onclick=()=>inspect(g);
      first.append(show);
      if(g.unclear)first.append(el("small","미확인 사항 있음","unknown"));
      for(const c of band){const cell=tr.insertCell();bindings.push([cell,c]);paint(cell,c,g);}
    }
  }
  sync();
  $("foldAll").onclick=()=>{
    const open=![...sections.values()].some(x=>x.open);
    for(const section of sections.values())section.set(open);
    grid.scrollTop=0;sync();
  };
  const top=grid.scrollTop,left=grid.scrollLeft;
  grid.replaceChildren(table);grid.scrollTop=top;grid.scrollLeft=left;
}
function render(){
  clearExport();showNotes();
  model=compare(rows,bases,$("basis").value);
  $("drop").hidden=!!rows.length;$("clear").hidden=!rows.length&&!warnings.length;
  $("result").hidden=!rows.length;$("notice").hidden=!warnings.length;
  $("hint").textContent="자료 확인 사항 "+warnings.length+"건";
  $("warnings").replaceChildren(...warnings.slice(0,100).map(s=>el("li",s)));
  const category=$("category"),previous=category.value;
  const categories=[...new Set(model.groups.map(g=>g.group))];
  category.replaceChildren(new Option("모든 보장군",""),...categories.map(group=>new Option(group,group)));
  if(categories.includes(previous))category.value=previous;
  renderStats();
  $("caution").textContent=CAUTION;
  for(const b of document.querySelectorAll("[data-mode]")){
    b.setAttribute("aria-pressed",String(b.dataset.mode===mode));
    if(!b.dataset.title)b.dataset.title=b.textContent;
    if(b.dataset.mode!=="design")b.textContent=b.dataset.title+" "+filtered(b.dataset.mode).length;
  }
  $("status").textContent=rows.length?"전체 "+rows.length+"건　·　원문 확인 "+rows.filter(r=>issues(r).length).length+"건":warnings.length?"읽을 수 있는 특약이 없습니다.":"";
  renderTable();
}
function renderStats(){
  $("summary").replaceChildren();
  for(const u of model.units){
    const plans=model.plans.filter(p=>unit(p.rows[0],model.basis)===u.key);
    const area=el("div",null,"plan p"+plans[0].index%3),{missing}=subtotal(u.rows);
    const detail=el("details");
    detail.append(el("summary","상품명·버전 "+plans.length+"건"));
    for(const p of plans){
      const fix=el("button","자료 정보 확인","fix");
      fix.onclick=()=>edit(p.rows.find(r=>!r.monthly)||p.rows[0]);
      detail.append(box(el("span",(p.index+1)+" · "+p.product),fix));

    }
    const n=u.counts;
    const stats=el("div","공통 "+n.common+" · 일부 "+n.partial+" · 고유 "+n.unique+(n.unknown?" · 보류 "+n.unknown:""),"stats");
    stats.append(el("div","최저 "+u.cells.filter(c=>c.low).length+"건 · 갱신 "+u.rows.filter(r=>r.renew!==UNKNOWN&&r.renew!=="비갱신").length+"건 · 갱신 미확인 "+u.rows.filter(r=>r.renew===UNKNOWN).length+"건"));
    for(const p of plans){
      const bill=p.rows.find(r=>num(r.due));
      if(bill&&bill.due!==subtotal(p.rows).sum)stats.append(el("div","설계 "+(p.index+1)+" 원문 납입액 "+won(bill.due)+
        (num(bill.savings)?" · 적립보험료 "+won(bill.savings):" · 할인·절사 등 차이 확인"),"diff"));
    }
    area.append(box(el("b",plans[0].company+" · "+plans.map(p=>p.index+1).join(", ")),el("small",u.rows.length+"건")),
      box(el("small",missing?"월납 합계 · "+missing+"건 제외":u.rows.some(r=>r.source.document)?"확인한 담보 월보험료":"원안 월보험료"),el("strong",sumText(u.rows))),stats,detail);
    $("summary").append(area);
  }
}
for(const b of document.querySelectorAll("[data-mode]"))b.onclick=()=>{
  mode=b.dataset.mode;$("grid").scrollTop=0;render();
};
$("category").onchange=$("query").oninput=()=>{$("grid").scrollTop=0;renderTable();};
async function download(kind){
  if(busy||!rows.length)return;
  clearExport();
  lock(true);$("status").textContent="파일 만드는 중";
  try{
    const excel=kind==="xlsx";
    const {library}=await readers();
    const bytes=excel?await (await import("./xlsx.mjs")).xlsx(model,await library("JSZip"),!!warnings.length):
      await (await import("./pdf.mjs")).pdf(model,toPrint(),await library("PDFLib"),!!warnings.length,($("range").value==="current"?mode:$("range").value)==="design");
    const a=$("again"),blob=new Blob([bytes],{type:excel?"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":"application/pdf"});
    a.href=URL.createObjectURL(blob);a.download="HWARANG_상품자료비교."+kind;
    a.textContent=(excel?"엑셀":"PDF")+" 다시 받기";a.hidden=false;
    a.click();exportTimer=setTimeout(clearExport,120000);
    $("status").textContent="다운로드 요청 완료 · "+(excel?rows.length:toPrint().reduce((n,g)=>n+g.cells.length,0))+"건";
  }catch{$("status").textContent="파일을 만들지 못했습니다. 자료의 크기와 비교 범위를 확인해 주세요.";}
  finally{lock(false);$("pdf").disabled=!toPrint().length;}
}
$("excel").onclick=()=>download("xlsx");$("pdf").onclick=()=>download("pdf");
