import {importFiles,library} from "./documents.mjs";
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
window.addEventListener("message",e=>{if(e.source===parent&&e.origin===location.origin&&e.data?.type==="streamlit:render")resize();});
let rows=[],warnings=[],serial=0,mode="all",controller=null,busy=false;
const bases=new Map();
let model=compare([]),shown=[];
function lock(flag){
  busy=flag;
  for(const id of ["add","browse","clear","excel","pdf"])$(id).disabled=flag;
  $("result").inert=flag;
  $("cancel").hidden=!controller;
}
async function load(files){
  if(!files.length||busy)return;
  controller=new AbortController();lock(true);
  try{
    const result=await importFiles(files,serial,controller.signal,(i,n,total)=>{
      $("status").textContent="자료 "+i+" / "+files.length+"　·　"+n+" / "+total+"쪽 읽는 중";
    });
    serial+=files.length;
    for(const r of result.rows){r.id=rows.length+1;rows.push(r);}
    warnings.push(...result.warnings);
    $("query").value="";mode="all";
    $("status").textContent=result.rows.length+"개 항목을 추가했습니다.";
    render();
  }catch{$("status").textContent=controller.signal.aborted?"이번 첨부를 중지했습니다.":"자료를 처리하지 못했습니다. 형식과 암호 설정을 확인해 주세요.";}
  finally{controller=null;lock(false);$("pdf").disabled=!shown.length;}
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
  rows=[];warnings=[];bases.clear();mode="all";serial=0;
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
  $("origin").textContent=origin(r);
  $("verbatim").textContent=[r.source.ocr?"OCR 판독값":"원본",v.name,v.company,v.product,v.amount||EMPTY,v.premium||EMPTY,v.pay,v.term,v.renew||UNKNOWN,v.condition].filter(Boolean).join("  ·  ");
  $("snippet").hidden=!r.snippet;
  if(r.snippet){
    previewURL=URL.createObjectURL(r.snippet);
    $("snippet").src=previewURL;
  }
  const inputs={};
  for(const [k,title,value,wide] of [
    ["company","보험사",r.company],["product","상품명·버전",r.product],
    ["name","특약명",r.name,true],["group","보장군",classify(r).group],["condition","지급조건",r.condition],
    ["amount","가입금액 (원)",r.amount],["premium","보험료 (원)",r.premium],
    ["pay","납입기간",r.pay],["term","보장기간",r.term],
    ["renew","갱신 여부·주기",r.renew],["frequency","납입주기",r.frequency||UNKNOWN]]){
    const label=el("label",title,wide?"wide":""),input=el("input");
    input.value=value??"";input.name=k;input.maxLength=1024;inputs[k]=input;label.append(input);fields.append(label);
  }
  $("back").onclick=()=>$("editor").close();
  $("correction").onsubmit=e=>{
    e.preventDefault();
    const a=Object.fromEntries(Object.entries(inputs).map(([k,input])=>[k,input.value.trim()]));
    for(const k of ["amount","premium"]){
      const n=money(a[k]);
      if(n===FAIL&&a[k]!==FAIL){$("invalid").textContent="금액 또는 상태를 다시 확인해 주세요.";inputs[k].focus();return;}
      a[k]=n;
    }
    if(!a.name){$("invalid").textContent="특약명을 입력해 주세요.";return;}
    const scope=plan(r),changed=a.name!==r.name;
    a.company||=UNKNOWN;a.product||=UNKNOWN;a.pay||=EMPTY;a.term||=EMPTY;
    a.frequency||=UNKNOWN;a.renew=renewal(a.renew);
    a.monthly=/^(월납|월|매월|1개월|월납입|monthly)$/i.test(norm(a.frequency))&&!/일시납|연납/.test(a.pay);
    if($("batch").checked)for(const other of rows){
      if(other.source.fileId===r.source.fileId&&plan(other)===scope){
        other.company=a.company;other.product=a.product;
        other.frequency=a.frequency;other.monthly=a.monthly&&!/일시납|연납/.test(other.pay);
        if(!eligible(other))other.selected=false;
      }
    }
    Object.assign(r,a,{reviewed:true});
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
  cell.append(actual,converted,track,terms);
  if(g.different||r.condition){
    const detail=el("details"),summary=el("summary",r.condition||r.label||"지급조건 원문","diff");
    detail.append(summary,el("small",r.name));cell.append(detail);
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
function renderTable(){
  totals();
  const grid=$("grid"),query=norm($("query").value).toLowerCase();
  const {plans,groups}=model;
  function visible(g){
    if(mode==="common"&&new Set(g.cells.map(c=>c.p.key)).size<2)return false;
    if(mode==="check"&&!g.unclear)return false;
    return !query||g.cells.some(({r})=>norm([g.name,g.group,r.name,r.label,r.company,r.condition].join(" ")).toLowerCase().includes(query));
  }
  shown=groups.filter(visible);
  if(mode==="design")shown=shown.map(g=>recalc({...g,cells:g.cells.filter(c=>c.r.selected).map(c=>({...c}))})).filter(g=>g.cells.length);
  $("pdf").disabled=!shown.length;
  if(!shown.length){grid.replaceChildren(el("p",mode==="design"?"전체 탭에서 원하는 특약을 선택해 주세요.":"표시할 항목이 없습니다."));return;}
  const table=el("table"),head=table.createTHead().insertRow();
  table.style.minWidth=165+plans.length*224+"px";
  head.append(el("th","보장 항목 / 환산 기준금액"));
  for(const p of plans)head.append(el("th",p.company+" · "+(p.index+1),"p"+p.index%3));
  const body=table.createTBody();
  for(const g of shown){
    const bindings=[],inputs=[];
    for(const band of lines(g,plans)){
      const tr=body.insertRow(),first=tr.insertCell();
      first.append(el("small",g.group),el("strong",g.name));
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
        for(const [cell,c] of bindings)paint(cell,c,g);
      };
      input.onblur=()=>{input.value=String(g.base);input.setCustomValidity("");input.removeAttribute("aria-invalid");};
      label.append(input," 만원");first.append(label);
      if(g.different)first.append(el("small","조건·원문 차이","diff"));
      if(g.unclear)first.append(el("small","미확인 사항 있음","unknown"));
      for(const c of band){const cell=tr.insertCell();bindings.push([cell,c]);paint(cell,c,g);}
    }
  }
  const top=grid.scrollTop,left=grid.scrollLeft;
  grid.replaceChildren(table);grid.scrollTop=top;grid.scrollLeft=left;
}
function render(){
  model=compare(rows,bases);
  $("drop").hidden=!!rows.length;$("clear").hidden=!rows.length&&!warnings.length;
  $("result").hidden=!rows.length;$("notice").hidden=!warnings.length;
  $("hint").textContent="자료 확인 사항 "+warnings.length+"건";
  $("warnings").replaceChildren(...warnings.slice(0,100).map(s=>el("li",s)));
  $("summary").replaceChildren();
  for(const p of model.plans){
    const area=el("div",null,"plan p"+p.index%3),{missing}=subtotal(p.rows);
    const detail=el("details");
    detail.append(el("summary","상품명·버전"),el("span",p.product));
    if(p.company===UNKNOWN||p.product===UNKNOWN||p.rows.some(r=>!r.monthly)){
      const fix=el("button","자료 정보 확인");
      fix.className="fix";
      fix.onclick=()=>edit(p.rows.find(r=>!r.monthly)||p.rows[0]);
      area.append(fix);
    }
    area.append(box(el("b",p.company+" · "+(p.index+1)),el("small",p.rows.length+"건")),
      box(el("small",missing?"월납 합계 · "+missing+"건 제외":"원안 월보험료"),el("strong",sumText(p.rows))),detail);
    $("summary").append(area);
  }
  $("caution").textContent=CAUTION;
  for(const b of document.querySelectorAll("[data-mode]"))b.setAttribute("aria-pressed",String(b.dataset.mode===mode));
  $("status").textContent=rows.length?"전체 "+rows.length+"건　·　확인 필요 "+rows.filter(r=>issues(r).length).length+"건":warnings.length?"읽을 수 있는 특약이 없습니다.":"";
  renderTable();
}
for(const b of document.querySelectorAll("[data-mode]"))b.onclick=()=>{
  mode=b.dataset.mode;$("grid").scrollTop=0;render();
};
$("query").oninput=()=>{$("grid").scrollTop=0;renderTable();};
async function download(kind){
  if(busy||!rows.length)return;
  lock(true);$("status").textContent="파일 만드는 중";
  try{
    const excel=kind==="xlsx";
    const bytes=excel?await (await import("./xlsx.mjs")).xlsx(model,await library("JSZip"),!!warnings.length):
      await (await import("./pdf.mjs")).pdf(model,shown,await library("PDFLib"),!!warnings.length,mode==="design");
    const a=el("a"),blob=new Blob([bytes],{type:excel?"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":"application/pdf"});
    a.href=URL.createObjectURL(blob);a.download="HWARANG_상품자료비교."+kind;
    document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),15000);
    $("status").textContent="다운로드 요청 완료 · 전체 "+rows.length+"건";
  }catch{$("status").textContent="파일을 만들지 못했습니다. 자료의 크기와 비교 범위를 확인해 주세요.";}
  finally{lock(false);$("pdf").disabled=!shown.length;}
}
$("excel").onclick=()=>download("xlsx");$("pdf").onclick=()=>download("pdf");
