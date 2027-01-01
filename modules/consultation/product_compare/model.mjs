import {compareScope,criterion} from "./scope.mjs";
import {grades} from "./catalog.mjs";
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
  // Mixed Korean place values must descend, with no repeated unit.
  if(/^[0-9,.]+[억천백십만]/.test(s)&&s.endsWith("원")){
    const whole=s.slice(0,-1).replace(/([천백십])(?=\d+[백십]?만)/g,"$1만");
    const pattern=/(\d{1,3}(?:,\d{3})+|\d+)(천만|백만|십만|억|만|천|백|십|)/gy;
    const place={억:1e8,천만:1e7,백만:1e6,십만:1e5,만:1e4,천:1e3,백:100,십:10,"":1};
    let start=0,last=Infinity,sum=0;
    while(start<whole.length){
      const m=pattern.exec(whole);
      if(!m)break;
      const unit=place[m[2]],part=Number(m[1].replaceAll(",",""))*unit;
      if(unit>=last||part>=last||!num(part))return FAIL;
      sum+=part;last=unit;start=pattern.lastIndex;
    }
    if(start===whole.length)return num(sum)?sum:FAIL;
  }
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
export const plan=r=>JSON.stringify([carrier(r.company),r.product,r.source?.document||r.company===UNKNOWN||r.product===UNKNOWN?r.source?.fileId:null]);
export const origin=r=>[r.source.file,r.source.sheet,r.source.page&&r.source.page+"쪽",r.source.row+"행",r.location,r.code].filter(Boolean).join(" · ");
export function issues(r) {
  const a=[];
  if(r.sharedPrice)a.push("묶음 보험료 확인");
  if(r.noSeparatePrice)a.push("개별 보험료 미기재");
  if(r.verifyTotal)a.push("원문 합계 확인");
  if(!r.reviewed&&r.source?.ocr)a.push("OCR 원문 대조");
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
export const canScale=r=>!r.sharedPrice&&eligible(r)&&num(r.amount)&&r.amount>0;
export function scale(r,base) {
  const b=money(base,10000);
  if(!canScale(r)||!num(b)||b===0)return null;
  const cents=BigInt(r.premium)*BigInt(b),d=BigInt(r.amount);
  const out=Number((2n*cents+d)/(2n*d));
  return num(out)?out:null;
}
export const conditionNames={target:"보장대상",diseases:"범위",kcd:"질병코드",trigger:"지급사유",times:"횟수·한도",
  facility:"의료기관",except:"제외",waiting:"면책",reduction:"감액",cycle:"갱신주기",limit:"갱신만기",tier:"수술 종별",schedule:"수술분류표"};
const explicit=x=>norm(x)&&!/(?:미확인|미기재|확인필요|약관확인|인식실패|추정|[?*]|^-$)/.test(norm(x));
// Qualifiers used to find the same comparison row are still material when
// assessing equality. An omitted restriction is not evidence of no restriction.
function namedLimits(r){
  let name=norm([r.parent||(/주요치료/.test(norm(r.group))?r.group:""),r.name].join(" "));
  if(name.includes("주요치료"))name+="/"+norm(r.condition);
  name=name.replace(/연간(?=\d+회)/g,"연").replace(/매회지급/g,"매회");
  const read=re=>[...new Set(name.match(re)||[])].sort().join("/");
  return {
    facility:read(/상급종합병원(?:플러스)?|종합병원|요양병원(?:제외)?|국립암센터,원자력병원포함/g),
    times:read(/(?:치료별)?연간?\d+(?:회|일|천만원)|(?:보험연도당|동일질병당)\d+회|치료별|최초1회|매회|수술(?:1회)?당|\d+일[-~]\d+일|\d+일(?:이상|한도)|\d+시간이상/g),
    except:read(/(?:유사암|특정질병|호르몬|치아파절|요양,(?:정신,)?한방병원)제외|전액본인부담포함|비급여|급여,연간/g),
    reduction:read(/감액없음/g)
  };
}
// A matching title alone is never proof of equal benefits. Equality is
// restricted to the stated dimensions in a complete, verified comparison.
export function assess(rows){
  const details=Object.keys(conditionNames).filter(k=>k!=="tier"),core=details.slice(0,9);
  if(rows.some(r=>grades.has(classify(r).axis)))core.push("schedule");
  const values=k=>new Set(rows.map(r=>r.facts?.[k]).filter(explicit).map(v=>criterion(k,v)));
  const limits=rows.map(namedLimits);
  const namedDifferences=details.filter(k=>new Set(limits.map(v=>v[k])).size>1);
  const differences=details.filter(k=>values(k).size>1||namedDifferences.includes(k));
  const result=status=>({status,fields:differences.map(k=>conditionNames[k])});
  if(rows.length<2||rows.some(r=>!r.reviewed&&r.source?.ocr))return result("판단 불가");
  if(differences.some(k=>core.includes(k)&&(values(k).size>1||new Set(limits.map(v=>v[k]).filter(Boolean)).size>1)))
    return result("범위 차이");
  if(namedDifferences.length)return result("판단 불가");
  const complete=rows.every(r=>core.every(k=>explicit(r.facts?.[k]))&&[r.renew,r.pay,r.term,r.frequency].every(explicit)&&
    (r.renew==="비갱신"||explicit(r.facts?.limit)&&(/\d+년/.test(norm(r.renew))||explicit(r.facts?.cycle)))&&
    !classify(r).uncertain&&explicit(r.condition));
  if(!complete)return result("판단 불가");
  const sameTitle=new Set(rows.map(r=>JSON.stringify([norm(r.parent),norm(r.name)]))).size===1;
  const axis=classify(rows[0]).axis;
  const sameEvent=axis&&rows.every(r=>!r.mapping&&classify(r).axis===axis);
  const same=(sameTitle||sameEvent)&&["pay","term","renew","frequency","condition"].every(k=>new Set(rows.map(r=>norm(r[k]))).size===1);
  return result(same?"동일 조건":"유사 조건");
}
export function recalc(group) {
  const valid=group.cells.map(c=>c.value=scale(c.r,group.base)).filter(num);
  const min=Math.min(...valid),max=Math.max(...valid);
  group.differences=[["name","원문명"],["condition","지급조건"],["pay","납입"],["term","보장기간"],["renew","갱신"],["frequency","납입주기"]]
    .filter(([key])=>new Set(group.cells.map(({r})=>norm(r[key]))).size>1).map(([,label])=>label);
  const active=group.cells.filter(c=>present(c.r)),compared=active.map(c=>c.r);
  const review=assess(compared);
  const fields=compareScope(group,active);
  if(fields.length&&review.status!=="범위 차이"){
    review.status=fields.includes("횟수·한도")&&active.every(c=>c.times.frequency&&(!c.r.source?.ocr||c.r.reviewed))?"범위 차이":"판단 불가";
  }
  review.fields=[...new Set([...review.fields,...fields])];
  group.judgment=review.status;
  group.rankBlocked=review.status==="범위 차이"||review.status==="판단 불가"&&review.fields.length>0;
  for(const c of group.cells){
    c.rankBlocked=group.rankBlocked;
    c.delta=!c.rankBlocked&&num(c.value)?c.value-min:null;
    c.low=c.delta===0&&valid.length>=2;
    c.width=!c.rankBlocked&&num(c.value)&&max>0?(100*c.value/max):0;
  }
  if(review.fields.length)group.differences.push(...review.fields);
  group.different=!!group.differences.length;
  group.nameOnly=group.differences.length===1&&group.differences[0]==="원문명";
  group.differenceLabel=!group.different?"":group.nameOnly?"담보명 차이":"조건·원문 차이";
  group.unclear=group.scope==="unknown"||compared.length>1&&review.status==="판단 불가"||group.cells.some(c=>issues(c.r).length>0);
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
  const identified=r=>r.company!==UNKNOWN&&(basis!=="plan"||r.product!==UNKNOWN);
  const units=new Map(),confirmed=new Set(rows.filter(identified).map(r=>unit(r,basis)));
  for(const r of rows){
    const k=unit(r,basis);
    if(!units.has(k))units.set(k,{key:k,company:carrier(r.company),product:r.product,rows:[],cells:[],counts:{common:0,partial:0,unique:0,unknown:0}});
    units.get(k).rows.push(r);
  }
  // Count distinct presenting insurers (or products), not rows or price values.
  for(const g of groups.values()){
    recalc(g);
    const active=g.cells.filter(c=>present(c.r));
    const covered=new Set(active.filter(c=>identified(c.r)).map(c=>unit(c.r,basis)));
    g.members=covered.size;g.total=confirmed.size;
    g.scope=!covered.size||active.some(c=>!identified(c.r))?"unknown":
      covered.size===1?"unique":covered.size===g.total?"common":"partial";
    g.scopeText=g.scope==="unknown"?"구분 보류":scopes[g.scope]+" · "+covered.size+"/"+g.total+(basis==="plan"?"상품":"사");
    if(g.scope==="unknown")g.unclear=true;
    for(const k of covered)units.get(k).counts[g.scope]++;
    for(const c of g.cells)units.get(unit(c.r,basis)).cells.push(c);
  }
  const order=Object.keys(scopes);
  const categories=new Map([...new Set([...groups.values()].map(g=>g.group))].map((name,i)=>[name,i]));
  const sections=new Map([...new Set([...groups.values()].map(g=>g.section))].map((s,i)=>[s,i]));
  const sorted=[...groups.values()].sort((a,b)=>categories.get(a.group)-categories.get(b.group)||
    sections.get(a.section)-sections.get(b.section)||a.order-b.order||order.indexOf(a.scope)-order.indexOf(b.scope));
  return {plans:[...plans.values()],groups:sorted,rows,units:[...units.values()],basis,unidentified:rows.filter(r=>!identified(r)).length};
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
  return !num(c.value)?"환산 제외":c.rankBlocked?"조건 확인":c.low?"최저":c.delta?"+"+won(c.delta):"단독";
}
