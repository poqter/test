import {money,norm,text,renewal,UNKNOWN,EMPTY,FAIL,OFF} from "./model.mjs";

const fields={
  parent:/^(?:상위|대표|묶음)(?:담보|보장|특약)(?:명|명칭|항목)?$/,
  detail:/^(?:세부|하위)(?:담보|보장|특약|치료)(?:명|명칭|항목|구분)?$/,
  original:/^설계서에적힌담보명|^원본(?:담보|특약|보장)명$/,
  name:/^(?:담보(?:사항|명칭|명|내용)?|보장(?:명칭|명|항목|내용|내역|내용및가입금액)|가입담보(?:명)?|특약(?:명칭|명)?|보험종목|상품명및특약명|보장내역및특약명|보장종목|RIDER|COVERAGE|NAME)$/i,
  amount:/^(?:보험가입금액|가입보험금액|가입금액|가입금|보장금액|가입|보험금액|AMOUNT|SUMINSURED)(?:\(?[억만천백]*원\)?|\(만원단위\)|KRW)?$/i,
  premium:/^(?:보장보험료|월납입보험료|월납보험료|월보험료|영업보험료|납입보험료|월액|보험료|월납액|PREMIUM|MONTHLY)(?:\(?[만천]*원\)?|\(월납\)|KRW)?$/i,
  company:/^(?:회사|보험회사|보험사|보험회사명|회사명|보험사명|보험기업|INSURER|COMPANY)$/i,
  product:/^(?:상품명|상품명및버전|상품명·버전|상품버전|보험상품명|보험상품|상품|PRODUCT)$/i,
  group:/^(보장군|담보군|보장분류|분류|GROUP)$/i,version:/^(버전|VERSION)$/i,
  pay:/^(?:납기|납입기간|납입|납입기한|납입만기|보험료납입기간|PAY)$/i,
  term:/^(?:보험기간|만기|보장기간|보험만기|보장만기|기간|TERM)$/i,
  both:/^(?:납기(?:및|[·/])?만기|납입(?:기간)?(?:및|[·/])?(?:보험기간|보장기간|만기|갱신))$/,
  renew:/^(갱신|갱신형|갱신여부|갱신구분|갱신정보|RENEWAL)$/i,
  cycle:/^(갱신주기|갱신기간)$/,
  frequency:/^(납입주기|납기구분|납입방법|납입방식|FREQUENCY)$/i,
  tier:/^(?:수술(?:종별|종수|등급|종구분|종류별)|종수술구분|종별|종수|종구분)$/,schedule:/^(?:수술)?분류표(?:명|구분|버전)?$/,
  notes:/^원문비고$/,condition:/^(보장조건|지급조건|비고|CONDITION)$/i,
  target:/^(보장대상|보상대상|대상자구분)$/,
  diseases:/^(대상질병|대상질환|보장범위|질병범위)$/,kcd:/^(질병코드|질병분류코드|KCD|KCD코드)$/i,
  trigger:/^(지급사유|지급요건|지급기준|보장개시|지급대상)$/,times:/^(지급횟수|지급빈도|지급한도|보장횟수)$/,
  facility:/^(병원|병원등급|병원종류|의료기관|병원제한)$/,except:/^(제외사항|보장제외|제외조건|면책사항)$/,
  waiting:/^(면책기간|대기기간)$/,reduction:/^(감액기간|감액조건)$/,limit:/^(갱신만기|최대갱신연령|갱신종료나이)$/,
  location:/^(설계서위치|출처|위치|SOURCE)$/i,code:/^(No\.?|번호|순번|담보번호|코드)$/i,
  page:/^(페이지|쪽|PAGE)$/i,line:/^(행번호|행|ROW)$/i,status:/^(가입여부|상태)$/i
};
export function field(label){
  const s=norm(label).replace(/[:*]/g,"");
  return Object.keys(fields).find(k=>fields[k].test(s));
}
export function header(values){
  const h={};
  values.forEach((v,i)=>{const k=field(v);if(k&&h[k]===undefined)h[k]=i;});
  if(h.detail!==undefined){
    if(h.name!==undefined)h.parent??=h.name;
    h.name=h.detail;
  }
  if(h.name===undefined&&h.original===undefined||h.amount===undefined&&h.premium===undefined)return null;
  return h;
}
export function metadata(line,meta) {
  const t=text(line);
  const co=t.match(/(?:보험사(?:명)?|회사명|INSURER)\s*[:：]\s*([^|·\t]+?)(?=\s+(?:상품|버전|PRODUCT)|\s*[|·\t]|$)/i);
  const prod=t.match(/(?:상품명|보험상품|상품\s*버전|PRODUCT)\s*[:：]\s*([^|\t]+)/i);
  if(co){if(co[1]!==meta.company){meta.product="";meta.frequency="";}meta.company=co[1].trim();}
  if(prod)meta.product=prod[1].trim();
  const unit=norm(t).match(/단위[:：]?(억원|백만원|만원|원)/);
  if(unit)meta.unit=unit[1];
  if(/월납|매월/.test(t))meta.frequency="월납";
  if(/연납|일시납|분기납/.test(t))meta.frequency=t.match(/연납|일시납|분기납/)[0];
}
function factor(v){return /억원/.test(v)?1e8:/백만원/.test(v)?1e6:/천만원/.test(v)?1e7:/만원/.test(v)?1e4:/천원/.test(v)?1e3:1;}
export function makeRow(h,labels,values,source,meta={}){
  const get=k=>text(values[h[k]]),name=get("original")||get("name")||get("parent")||FAIL;
  const label=get("original")?get("name"):"",loc=get("location");
  const combined=get("both");
  const pay=get("pay")||combined.match(/\d+\s*년\s*납|전기납|일시납/)?.[0];
  const term=get("term")||combined.match(/\d+\s*세(?:만기)?|종신|\d+\s*년만기/)?.[0];
  const company=get("company")||meta.company||UNKNOWN;
  const product=[get("product")||meta.products?.get(company)||meta.product,get("version")].filter(Boolean).join(" ")||UNKNOWN;
  const frequency=get("frequency")||meta.frequency||(/월|MONTHLY/i.test(labels[h.premium])?"월납":"");
  const monthly=/^(월납|월|매월|1개월|월납입|monthly)$/i.test(norm(frequency))&&!/일시납|연납/.test(pay||"");
  const off=norm(get("status"))===OFF;
  function getMoney(k){
    if(off)return OFF;
    const label=norm(labels[h[k]]);
    const unit=/원|KRW/i.test(label)?label:k==="amount"?meta.unit:"원";
    const raw=get(k);
    if(source.ocr&&!raw)return FAIL;
    if(!unit&&/^[\d,.]+$/.test(raw)&&Number(raw)!==0)return FAIL;
    return money(raw,factor(unit));
  }
  const amount=getMoney("amount"),premium=getMoney("premium");
  const cycle=get("cycle");
  const rawRenew=get("renew")||combined.match(/\d+년갱신/)?.[0];
  const initial=renewal(rawRenew||cycle,name);
  const renew=cycle&&/^\d+년$/.test(norm(cycle))?
    (!rawRenew||initial==="갱신"?cycle+" 갱신":initial==="비갱신"?UNKNOWN:initial):initial;
  const facts=Object.fromEntries(["target","diseases","kcd","trigger","times","facility","except","waiting","reduction","limit","cycle","tier","schedule"].map(k=>[k,get(k)]));
  const notes=h.notes===undefined?get("condition"):get("notes");
  const condition=h.notes!==undefined&&get("condition")||Object.entries(h).filter(([k])=>(k==="condition"||Object.hasOwn(facts,k))&&get(k))
    .map(([k,i])=>k==="condition"?get(k):text(labels[i])+" "+get(k)).join(" · ");
  const parent=get("parent")||(/주요치료|통합치료|[0-9IV]종.*수술|수술.*[0-9IV]종/.test(norm(get("group")))?get("group"):"");
  const r={source:{...source,page:get("page")||loc.match(/(\d+)\s*쪽/)?.[1]||source.page},
    name,label,parent,group:get("group"),company,product,condition,facts,notes,
    location:[loc,get("line")&&get("line")+"행"].filter(Boolean).join(" "),code:get("code"),
    amount,premium,frequency,monthly,pay:pay||EMPTY,term:term||EMPTY,renew,selected:false};
  r.original=Object.freeze({name,company,product,parent:r.parent,amount:get("amount"),premium:get("premium"),
    pay:get("pay")||combined,term:get("term"),renew:rawRenew,frequency,condition:r.condition});
  return r;
}
const skipped=s=>/^(?:(?:보장|적립|월|월납|납입|총)?보험료)?(?:총합계|소계|합계|합산|총계|계|합계보험료)(?:\(?원\)?)?$/i.test(norm(s));
export function tableRows(table,source,meta={},warnings=[]){
  let h=null,labels=[],last={};
  const out=[];
  for(const {values:v,n} of table){
    const head=header(v);
    if(head){h=head;labels=v;last={};continue;}
    const present=v.filter(x=>text(x));
    if(!present.length)continue;
    if(!h||present.length===1&&/(?:보험사|상품명|INSURER|PRODUCT)\s*[:：]/i.test(present[0])){
      metadata(present.join(" | "),meta);
      if(field(present[0])==="company"&&present.length===2)meta.company=present[1];
      if(field(present[0])==="product"&&present.length===2)meta.product=present[1];
      continue;
    }
    const title=v[h.original]||v[h.name]||v[h.parent];
    if(skipped(title)||skipped(present[0]))continue;
    if(!text(title)&&!text(v[h.premium])&&!text(v[h.amount]))continue;
    if(!title||present.length===1)warnings.push(n+"행 원문 확인");
    if(v[h.company]&&v[h.company]!==last.company)last={};
    for(const key of ["company","product"])if(text(v[h[key]]))last[key]=v[h[key]];
    const row=makeRow(h,labels,v,{...source,row:n},{...meta,...last});
    out.push(row);
  }
  return out;
}

// Minimal bounded OOXML reader. Read only worksheet values and local relationships.
// Formula source, external links, embedded objects and macros are never evaluated.
const decode=s=>s.replace(/&(#x[\da-fA-F]+|#\d+|amp|gt|lt|quot|apos);/g,(_,k)=>
  k[0]==="#"?String.fromCodePoint(parseInt(k[1]==="x"?k.slice(2):k.slice(1),k[1]==="x"?16:10)):
    ({amp:"&",gt:">",lt:"<",quot:'"',apos:"'"})[k]);
const attr=(s,k)=>decode(s.match(new RegExp("(?:^|\\s)"+k+"\\s*=\\s*[\"']([^\"']*)[\"']"))?.[1]||"");
const strings=s=>[...s.matchAll(/<t(?:\s[^>]*)?>([\s\S]*?)<\/t>/g)].map(m=>decode(m[1])).join("");
const column=ref=>[...ref].reduce((a,b)=>26*a+b.charCodeAt(0)-64,0)-1;
function sheetRows(xml,shared) {
  const rows=[];
  for(const m of xml.matchAll(/<row\b([^>]*?)>([\s\S]*?)<\/row>/g)){
    const values=[],n=Number(attr(m[1],"r"))||rows.length+1;
    for(const c of m[2].matchAll(/<c\b([^>]*?)(?:\/>|>([\s\S]*?)<\/c>)/g)){
      const ref=attr(c[1],"r").match(/^[A-Z]+/)?.[0];
      const i=ref?column(ref):values.length;
      if(i>1023)continue;
      const type=attr(c[1],"t"),body=c[2]||"",v=body.match(/<v\b[^>]*>([\s\S]*?)<\/v>/)?.[1];
      const item=type==="inlineStr"?strings(body):type==="e"||(!v&&/<f\b/.test(body))?FAIL:
        type==="s"?shared[Number(v)]??FAIL:decode(v??"");
      if(item.length>32767)throw Error("cell");
      values[i]=item;
    }
    if(values.length)rows.push({values,n});
    if(rows.length>25000)throw Error("rows");
  }
  // Only an explicit vertical merge in a parent column supplies context.
  // Never carry a previous title through ordinary empty cells or prices.
  const merges=new Map();
  for(const m of xml.matchAll(/<mergeCell\b[^>]*\bref=["']([A-Z]+)(\d+):\1(\d+)["']/g)){
    merges.set(m[2]+":"+column(m[1]),Number(m[3]));
  }
  if(merges.size){
    let h,until=0,parent="";
    for(const {n,values} of rows){
      const head=header(values);
      if(head){h=head;until=0;continue;}
      const pos=h?.parent??h?.group;
      if(pos===undefined)continue;
      if(values[pos]){
        parent=values[pos];until=merges.get(n+":"+pos)||0;
      }else if(n<=until&&values[h.name])values[pos]=parent;
    }
  }
  return rows;
}
export async function workbook(file,source,Zip){
  const zip=await Zip.loadAsync(await file.arrayBuffer());
  const entries=Object.values(zip.files);
  if(entries.length>2000||entries.reduce((a,e)=>a+(e._data?.uncompressedSize||0),0)>64*1024*1024)throw Error("size");
  async function read(path){
    const xml=await zip.file(path)?.async("string")||"";
    if(/<!DOCTYPE|<!ENTITY/.test(xml))throw Error("doctype");
    return xml.replace(/<(\/?)(?:x|x14ac):/g,"<$1");
  }
  const shared=[...(await read("xl/sharedStrings.xml")).matchAll(/<si\b[^>]*>([\s\S]*?)<\/si>/g)].map(m=>strings(m[1]));
  const rel=new Map([...(await read("xl/_rels/workbook.xml.rels")).matchAll(/<Relationship\b([^>]+)>/g)].map(m=>[attr(m[1],"Id"),attr(m[1],"Target")]));
  const sheets=[];
  for(const m of (await read("xl/workbook.xml")).matchAll(/<sheet\b([^>]+)>/g)){
    const target=rel.get(attr(m[1],"r:id"))?.replace(/^\/?xl\//,"");
    if(!/^worksheets\/[\w.-]+\.xml$/.test(target||""))continue;
    sheets.push({sheet:attr(m[1],"name"),table:sheetRows(await read("xl/"+target),shared)});
  }
  const rows=[],warnings=[];
  // The reference planner contains a source register and two derived views.
  const reference=sheets.some(s=>s.table.some(({values:v})=>header(v)?.original!==undefined));
  const ownRegister=sheets.some(s=>s.sheet==="조합 설계"&&s.table.some(({values:v})=>
    header(v)?.original!==undefined&&v.includes("표준 비교 항목")&&v.includes("원본 위치")));
  for(const {sheet,table} of sheets){
    if(reference&&["전체 특약 비교표","보험료 단가 비교"].includes(sheet))continue;
    if(ownRegister&&["전체 특약 비교","환산 보험료 비교"].includes(sheet))continue;
    const products=new Map(),meta={products};
    const raw=table.find(({values:v})=>header(v)?.original!==undefined);
    if(raw){
      const h=header(raw.values);
      for(const {values:v,n} of table){
        if(n>=raw.n)break;
        if(v[h.location]&&v[h.original])products.set(v[h.location],v[h.original]);
      }
    }
    const list=tableRows(table,{...source,sheet},meta,warnings);
    rows.push(...list);
    if(!list.length)warnings.push(sheet+" · 특약 표 확인 필요");
  }
  if(!rows.length&&!warnings.length)warnings.push("표 머리글 확인 필요");
  return {rows,warnings};
}
