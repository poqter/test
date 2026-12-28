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
// Narrow matches first. Generic terms provide hints, never automatic equivalence.
const rules=[
  [/유사암진단|유사암.*진단비$/,"암 진단","유사암 진단",200],
  [/소액암진단/,"암 진단","소액암 진단",200],
  [/뇌혈관질환진단/,"뇌심장 진단","뇌혈관질환 진단",1000],
  [/허혈성심장질환진단/,"뇌심장 진단","허혈성심장질환 진단",1000],
  [/뇌졸중진단/,"뇌심장 진단","뇌졸중 진단",1000],
  [/급성심근경색(?:증)?진단/,"뇌심장 진단","급성심근경색 진단",1000],
  [/항암방사선(?!약물)/,"항암 치료","항암방사선 치료",1000],
  [/표적항암약물/,"항암 치료","표적항암약물 치료",1000],
  [/항암약물(?!방사선)/,"항암 치료","항암약물 치료",1000],
  [/질병수술/,"수술","질병 수술",20],
  [/상해수술/,"수술","상해 수술",20],
  [/깁스치료/,"골절 및 화상","깁스 치료",20],
  [/골절진단/,"골절 및 화상","골절 진단",20],
  [/화상진단/,"골절 및 화상","화상 진단",20],
  [/일반상해사망/,"사망·장해","일반상해 사망",1000],
  [/질병사망/,"사망·장해","질병 사망",1000],
  [/일반암진단|^암(?:\(유사암제외\))?진단|[)】\]]암진단/,"암 진단","암 진단",1000],
];
const hints=[
  [/주계약|기본계약/,"주계약"],[/납입면제|납입지원/,"납입 면제·지원"],[/간병|간호/,"간병"],
  [/관절|연골/,"관절"],[/순환계|심장|뇌혈관|심혈관/,"뇌·심장"],[/수술/,"수술"],
  [/항암|암.*치료/,"항암 치료"],[/암.*진단/,"암 진단"],[/진단/,"기타 진단"],
  [/입원|통원/,"입원·통원"],[/장해|사망/,"사망·장해"],[/치료|약물|재활/,"치료"],
  [/배상|재물/,"배상·재물"],[/치아|치주/,"치아"],[/후유|상해/,"상해"]
];
export function classify(r) {
  const title=r.label||r.name, s=norm(title), raw=norm(r.name);
  const separate=/재진단|특정암|전이암|이차암|고액암|계속받는|통합암|[1-9]종|[1-9]대|표적|중입자|호르몬(?!제외)|면역|로봇|다빈치|방사선(?:및|·)?약물|약물(?:및|·)?방사선|보험료납입|납입지원/.test(s);
  const rule=(!separate||s.startsWith("표적항암약물"))&&rules.find(([re])=>re.test(s));
  const group=r.group||rule?.[1]||hints.find(([re])=>re.test(s))?.[1]||"분류 미정";
  const name=rule?.[2]||title||FAIL;
  // A novel rider keeps its own raw key, including riders with the same short title.
  const key=rule?"family:"+name:"raw:"+(raw||r.id);
  return {group,name,key,base:rule?.[3]||(num(r.amount)&&r.amount>0?r.amount/10000:1000),
    uncertain:!rule&&!r.group||!raw||raw===norm(FAIL)};
}
export const plan=r=>JSON.stringify([r.company,r.product,r.company===UNKNOWN||r.product===UNKNOWN?r.source.fileId:null]);
export const origin=r=>[r.source.file,r.source.sheet,r.source.page&&r.source.page+"쪽",r.source.row+"행",r.location,r.code].filter(Boolean).join(" · ");
export function issues(r) {
  const a=[];
  if(!r.reviewed&&r.source.ocr)a.push("OCR 원문 대조");
  if(classify(r).group==="분류 미정"||!r.reviewed&&classify(r).uncertain)a.push("보장군 확인 필요");
  if(r.name===FAIL||!r.name)a.push("담보명 확인");
  if(r.company===UNKNOWN||r.product===UNKNOWN)a.push("보험사·상품 확인");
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
  group.different=new Set(group.cells.map(({r})=>JSON.stringify([norm(r.name),r.condition,r.pay,r.term,r.renew]))).size>1;
  group.unclear=group.cells.some(c=>issues(c.r).length>0);
  return group;
}
export function compare(rows,bases=new Map()){
  const plans=new Map(),groups=new Map();
  for(const r of rows){
    const k=plan(r),a=classify(r);
    if(!plans.has(k))plans.set(k,{key:k,company:r.company,product:r.product,index:plans.size,rows:[]});
    const p=plans.get(k);p.rows.push(r);
    if(!groups.has(a.key))groups.set(a.key,{...a,base:bases.get(a.key)??a.base,cells:[]});
    groups.get(a.key).cells.push({r,p});
  }
  return {plans:[...plans.values()],groups:[...groups.values()].map(recalc),rows};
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
