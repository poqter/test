import {classify} from "./classify.mjs";
import {carrier} from "./insurers.mjs";
// A comparison family is a display axis. Never coalesce source rows or their prices.
export const UNKNOWN="미확인", EMPTY="미기재", OFF="미가입", FAIL="인식 실패";
export const CAUTION="최저 환산보험료는 최적 보장을 의미하지 않습니다. 비례 환산값은 실제 견적이나 가입 가능 금액이 아닙니다.";
export const TERMS="필수 주계약·의무부가·최소보험료 및 인수조건 확인 필요 · 선택 합계는 실제 견적과 다를 수 있습니다.";
export const text=x=>String(x??"").trim();
export const norm=x=>text(x).normalize("NFKC").replace(/\s+/g,"");
export const num=x=>Number.isSafeInteger(x)&&x>=0;
export const fmt=x=>Number(x).toLocaleString("ko-KR",{maximumFractionDigits:4});
export const won=x=>num(x)?fmt(x)+"원":x;
export const man=x=>num(x)?fmt(x/10000)+"만원":x;
export function money(value,unit=1) {
  const s=norm(value).replace(/^₩/,"");
  if(/^(미가입|가입안함|미선택|불가입)$/.test(s))return OFF;
  if(/^(|미기재|미표기|기재없음|없음)$/.test(s))return EMPTY;
  const compound=s.match(/^(\d+)만(\d{1,4}|\d,\d{3})원$/);
  if(compound)return money(compound[1]+compound[2].replace(",","").padStart(4,"0")+"원");
  if(!/^(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,4})?(?:억원?|백만원?|천만원?|만원?|천원?|원)?$/.test(s))return FAIL;
  const scale=s.includes("억")?1e8:s.includes("천만")?1e7:s.includes("백만")?1e6:
    s.includes("만")?10000:s.includes("천")?1000:s.endsWith("원")?1:unit;
  const v=parseFloat(s.replaceAll(",",""))*scale;
  return num(Math.round(v))&&Math.abs(v-Math.round(v))<.00001?Math.round(v):FAIL;
}
export function renewal(s,name="") {
  const v=norm(s);
  if(/[*※?]|미확인|미기재|추정|별도확인/.test(v))return UNKNOWN;
  if(/^(?:비갱신|갱신없음|비갱신형|N|아니오)$/i.test(v))return "비갱신";
  if(/^(?:Y|예)$/i.test(v))return "갱신";
  if(/^(?:\d+년)?갱신|\d+년갱신/.test(v))return text(s);
  if(/비갱신형/.test(name))return "비갱신";
  return /갱신형/.test(name)?"갱신":UNKNOWN;
}
export {classify};
export const plan=r=>JSON.stringify([carrier(r.company),r.product,r.company===UNKNOWN||r.product===UNKNOWN?r.source.fileId:null]);
export const origin=r=>[r.source.file,r.source.sheet,r.source.page&&r.source.page+"쪽",r.source.row+"행",r.location,r.code].filter(Boolean).join(" · ");
export function issues(r) {
  const a=[];
  if(!r.reviewed&&r.source.ocr)a.push("OCR 원문 대조");
  if(classify(r).uncertain)a.push("보장군 확인 필요");
  if(r.name===FAIL||!r.name)a.push("담보명 확인");
  if(r.company===UNKNOWN||r.product===UNKNOWN)a.push("보험사·상품 확인");
  if(!r.condition||/미확인|확인필요|약관확인/.test(norm(r.condition)))a.push("지급조건 미확인");
  if(r.renew===UNKNOWN)a.push("갱신 미확인");
  if([r.pay,r.term].some(x=>[FAIL,UNKNOWN,EMPTY].includes(x)))a.push("기간 확인");
  if([r.amount,r.premium].includes(FAIL))a.push(FAIL);
  if([r.amount,r.premium].includes(EMPTY))a.push(EMPTY);
  if(!r.monthly)a.push("납입주기 확인");
  if(r.amount===0)a.push("가입금액 0원");
  return a;
}
export const eligible=r=>r.monthly&&num(r.premium)&&r.amount!==OFF;
export const canScale=r=>eligible(r)&&num(r.amount)&&r.amount>0;
export function scale(r,base) {
  const b=money(base,10000);
  if(!canScale(r)||!num(b)||b===0)return null;
  const cents=BigInt(r.premium)*BigInt(b),d=BigInt(r.amount);
  const out=Number((2n*cents+d)/(2n*d));
  return num(out)?out:null;
}
export function recalc(group) {
  const valid=group.cells.map(c=>c.value=scale(c.r,group.base)).filter(num);
  const min=Math.min(...valid),max=Math.max(...valid);
  for(const c of group.cells){
    c.delta=num(c.value)?c.value-min:null;
    c.low=c.delta===0&&valid.length>=2;
    c.width=num(c.value)&&max>0?(100*c.value/max):0;
  }
  group.differences=[["name","원문명"],["condition","지급조건"],["pay","납입"],["term","보장기간"],["renew","갱신"],["frequency","납입주기"]]
    .filter(([key])=>new Set(group.cells.map(({r})=>norm(r[key]))).size>1).map(([,label])=>label);
  group.different=!!group.differences.length;
  group.unclear=group.cells.some(c=>issues(c.r).length>0);
  return group;
}
export const scopes={common:"공통",partial:"일부 공통",unique:"고유",unknown:"구분 보류"};
export const present=r=>r.amount!==OFF&&r.premium!==OFF;
export function unit(r,basis){
  return basis==="plan"?plan(r):carrier(r.company);
}
export function compare(rows,bases=new Map(),basis="company"){
  const plans=new Map(),groups=new Map();
  for(const r of rows){
    const k=plan(r),a=classify(r);
    if(!plans.has(k))plans.set(k,{key:k,company:r.company,product:r.product,index:plans.size,rows:[]});
    const p=plans.get(k);p.rows.push(r);
    if(!groups.has(a.key))groups.set(a.key,{...a,base:bases.get(a.key)??a.base,cells:[]});
    groups.get(a.key).cells.push({r,p});
  }
  const units=new Map(),complete=rows.every(r=>r.company!==UNKNOWN&&(basis!=="plan"||r.product!==UNKNOWN));
  for(const r of rows){
    const k=unit(r,basis);
    if(!units.has(k))units.set(k,{key:k,company:carrier(r.company),product:r.product,rows:[],cells:[],counts:{common:0,partial:0,unique:0,unknown:0}});
    units.get(k).rows.push(r);
  }
  // Count distinct presenting insurers (or products), not rows or price values.
  for(const g of groups.values()){
    recalc(g);
    const covered=new Set(g.cells.filter(c=>present(c.r)).map(c=>unit(c.r,basis)));
    g.members=covered.size;g.total=units.size;
    g.scope=!complete||!covered.size?"unknown":covered.size===1?"unique":covered.size===units.size?"common":"partial";
    g.scopeText=scopes[g.scope]+" · "+covered.size+"/"+g.total+(basis==="plan"?"상품":"사");
    if(g.scope==="unknown")g.unclear=true;
    for(const k of covered)units.get(k).counts[g.scope]++;
    for(const c of g.cells)units.get(unit(c.r,basis)).cells.push(c);
  }
  const order=Object.keys(scopes);
  const sorted=[...groups.values()].sort((a,b)=>order.indexOf(a.scope)-order.indexOf(b.scope));
  return {plans:[...plans.values()],groups:sorted,rows,units:[...units.values()],basis};

}
export function subtotal(rows){
  let sum=0,missing=0;
  for(const r of rows){
    if(eligible(r))sum+=r.premium;
    else if(r.amount!==OFF&&r.premium!==OFF)missing++;
  }
  return {sum,missing};
}
// Preserve duplicates in each product with separate display lines.
export function lines(g,plans) {
  const byPlan=plans.map(p=>g.cells.filter(c=>c.p===p));
  return Array.from({length:Math.max(0,...byPlan.map(a=>a.length))},(_,i)=>byPlan.map(a=>a[i]));
}
export const sumText=rows=>rows.length&&!rows.some(eligible)?"합계 미확인":won(subtotal(rows).sum);
export const selected=rows=>rows.filter(r=>r.selected&&eligible(r));
export function delta(c){
  return !num(c.value)?"환산 제외":c.low?"최저":c.delta?"+"+won(c.delta):"단독";
}
