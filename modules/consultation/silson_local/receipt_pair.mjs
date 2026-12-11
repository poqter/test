import { amount } from "./rules.mjs";

const sum = numbers => numbers.reduce((a,b)=>a+b,0);
const same = (a,b) => a.length===b.length && a.every((v,i)=>v===b[i]);
const keyText = s => s.replace(/[\s·]/g,"").toLowerCase();
const linesOf = text => text.normalize("NFKC").split("\n").map(l=>l.trim()).filter(Boolean);
const money = ["covered","fund","full","private"];

export function isItemized(text) {
  return linesOf(text).slice(0,6).some(line=>/^진료비(?:계산서영수증)?(?:세부산정내역|세부내역|상세내역)(?:서)?$/.test(keyText(line)));
}

function single(lines, regex, translate=keyText) {
  const list=new Set(lines.map(l=>l.match(regex)?.[1]).filter(Boolean).map(translate).filter(Boolean));
  return list.size===1 ? [...list][0] : "";
}
export function documentKey(text) {
  const lines=linesOf(text).slice(0,25);
  const date=single(lines,/^(?:진료일자|진료일|진료일시)\s*[:：]?\s*(20\d\d[.\-/년 ]+\d{1,2}[.\-/월 ]+\d{1,2})일?\s*$/,value=>{
    const [y,m,d]=value.split(/\D+/).map(Number), dt=new Date(Date.UTC(y,m-1,d));
    return dt.getUTCMonth()===m-1&&dt.getUTCDate()===d ? dt.toISOString().slice(0,10) : "";
  });
  const hospital=single(lines,/^(?:요양기관명|의료기관명|병원명)\s*[:：]\s*([가-힣A-Za-z0-9 ()·]{3,60})$/);
  const receiptNo=single(lines,/^(?:진료비\s*)?(?:영수증|계산서)\s*(?:발급\s*)?번호\s*[:：]\s*([A-Z0-9-]{3,35})$/i);
  const patient=single(lines,/^(?:환자|수진자)\s*(?:성명|이름)\s*[:：]\s*([가-힣A-Za-z ]{2,35})$/);
  return {identity:date&&hospital?JSON.stringify([date,hospital]):"",receiptNo,patient};
}

export function itemizedPage(text, scanned=false) {
  const key=documentKey(text);
  const detail={kind:"itemized",key,scanned,statement:null};
  const lines=linesOf(text);
  const packed=lines.map(keyText).join("");
  // The four amount columns must be unambiguous and in the printed order.
  if(!/본인부담금공단부담금(?:급여)?전액본인부담금?비급여/.test(packed))return detail;
  const rows=[], declared=[];
  for(const line of lines){
    const cells=line.split(/\s{2,}|\t+/);
    if(/^합계$/.test(keyText(cells[0]))){
      const nums=cells.slice(1).map(amount);
      if(nums.length===4&&nums.every(x=>x!==null))declared.push(nums);
      else if(nums.length===5&&nums.every(x=>x!==null)&&nums[0]===sum(nums.slice(1)))declared.push(nums.slice(1));
      continue;
    }
    const name=cells.at(-9), code=cells.at(-10);
    if(cells.length<10||!/[가-힣A-Za-z]/.test(name??"")||!/^[-.A-Za-z0-9]{2,24}$/.test(code??""))continue;
    const figures=cells.slice(-8).map(amount);
    if(figures.some(n=>n===null)||figures[3]!==sum(figures.slice(4)))continue;
    const excluded=/^(?:진단서발급(?:비용|수수료)?|사본발급(?:비용|수수료)?|제증명료)$/.test(keyText(name));
    rows.push({name,code,amounts:figures.slice(4),won:figures[7],excluded});
  }
  if(declared.length!==1||!rows.length||!same(declared[0],money.map((_,i)=>sum(rows.map(r=>r.amounts[i])))))return detail;
  return {...detail,statement:{rows,totals:declared[0]}};
}

// Without a unique, fully identified receipt, additional itemized OCR
// cannot contribute to the current matching or payout rules.
export function canUseItemizedEvidence(pages) {
  const candidates=pages.filter(p=>p.kind==="candidate"&&p.identity);
  const counts=new Map();
  for(const p of candidates)counts.set(p.identity,(counts.get(p.identity)??0)+1);
  return candidates.some(p=>counts.get(p.identity)===1&&
    (p.key?.receiptNo||p.key?.patient)&&money.every(k=>amount(p.values[k])!==null));
}

export function pairStatements(pages) {
  const receipts=pages.flatMap((page,id)=>page.kind==="candidate"&&page.identity?[{page,id}]:[]);
  const details=pages.filter(p=>p.kind==="itemized");
  const byVisit=new Map(), statementsByVisit=new Map(), paired=new Map(), conflicts=new Map();
  for(const {page} of receipts)byVisit.set(page.identity,(byVisit.get(page.identity)??0)+1);
  for(const detail of details){
    if(!detail.key?.identity)continue;
    if(!statementsByVisit.has(detail.key.identity))statementsByVisit.set(detail.key.identity,[]);
    statementsByVisit.get(detail.key.identity).push(detail);
  }
  for(const {page,id} of receipts){
    if(byVisit.get(page.identity)!==1)continue;
    // Multiple statements for a visit may be copies, partial periods or separate
    // services. Never choose one silently, even if one happens to total correctly.
    const options=statementsByVisit.get(page.identity)??[];
    if(options.length!==1)continue;
    const detail=options[0];
    const pairKey=page.key??{};
    const sameNumber=Boolean(pairKey.receiptNo&&pairKey.receiptNo===detail.key.receiptNo);
    const samePatient=Boolean(pairKey.patient&&pairKey.patient===detail.key.patient);
    const conflictingColumns=detail.statement?.totals.flatMap((total,i)=>{
      const read=amount(page.values[money[i]]);
      if(read===null||read===total)return [];
      return [["급여 본인부담","공단부담","전액본인부담","비급여"][i]+" 영수증 "+read+"원 / 세부내역 "+total+"원 (차이 "+Math.abs(read-total)+"원)"];
    })??[];
    if((sameNumber||samePatient)&&conflictingColumns.length){
      conflicts.set(id,conflictingColumns.join(", "));
    }
    if(!detail.statement||(!sameNumber&&!samePatient)||
      (pairKey.receiptNo&&detail.key.receiptNo&&pairKey.receiptNo!==detail.key.receiptNo)||
      (pairKey.patient&&detail.key.patient&&pairKey.patient!==detail.key.patient)||
      !same(money.map(k=>amount(page.values[k])),detail.statement.totals))continue;
    paired.set(id,detail);
  }
  return {paired,conflicts,unpaired:details.length-paired.size};
}
