import {graded,schedule,sectionFor} from "./grades.mjs";
import {compact,catalog,terms,families} from "./catalog.mjs";
import {carrier,companyTerms} from "./insurers.mjs";

const hints=[
  [/주계약|기본계약/,"주계약"],[/^보험료납입|납입면제사유|납입지원/,"납입 면제·지원"],
  [/간병|간호/,"간병"],[/치매|요양등급/,"치매·장기요양"],[/치아|치주|임플란트/,"치아"],
  [/종수술/,"종수술"],[/수술/,"수술"],[/암.*치료/,"항암 치료"],[/암.*진단/,"암 진단"],
  [/심장|뇌혈관|심혈관|순환계/,"뇌심장 진단"],[/진단/,"기타 진단"],
  [/입원|통원/,"입원·통원"],[/장해/,"후유장해"],[/사망/,"사망"],[/치료|약물|재활/,"치료"],
  [/배상|재물/,"배상·재물"],[/자동차|운전자/,"운전자"],[/관절/,"관절"]
];
// Match whole names only. The full original, including these plan descriptors,
// stays with the row for comparison, local-rule matching and export.
function spelling(company,raw){
  let s=raw.replace(/^(?:\[건강\]|\(무\)|무배당|\(간편\)|\[갱신형\]|\(갱신형\)|\(비갱신형\))+/,"")
    .replace(/(?:무배당|최초계약|\(갱신형\)|\(비갱신형\)|\(\d+년갱신\))+$/,"");
  if(company==="KB라이프"){
    s=s.replace(/^\(간편\d+(?:\.\d+){2}\)/,"")
      .replace(/\((?:해약환급금미지급형|계약자적립액미지급형|납입면제형)\)/g,"");
  }
  if(company==="미래에셋생명"){
    s=s.replace(/특약W(?=\(|\[|$)/g,"특약").replace(/\[해약환급금이없는유형\]|\[W\]/g,"");
  }
  if(company==="흥국화재")s=s.replace(/\(건강고지형\)$/,"");
  if(company==="라이나생명")s=s.replace(/^라이나다이렉트/,"");
  if(company==="신한라이프")s=s.replace(/^\(N\)/,"");
  s=s.replace(/(입원(?:비|일당)\(1일[-~]\d+일\))(?:III|II|I)$/,"$1");
  // Explicit version suffixes are display variants, not payout tiers.
  s=s.replace(/(진단비?|수술비?|치료비?|납입지원보장)(?:VIII|VII|VI|IV|V|III|II|I)(?=특약|[(_·:–—-]|$)/g,"$1");
  s=s.replace(/\(치아파절포함,연간1회한\)$/,"(치아파절포함)");
  // Keep exclusions affecting the insured event in the lookup key.
  s=s.replace(/(?:\((?:최초1회(?:한도|한)?|수술(?:1회)?당|매회(?:지급)?|1일이상|1일[-~]\d+일|(?:치료별)?(?:연간?|보험연도당)\d+회(?:한도|한)?|연간\d+(?:일(?:한도|이상)|천만원한도)|1일이상\d+일한도|1일당\d+시간이상|급여,연간\d+회한|감액없음|상급종합병원(?:플러스)?|종합병원|요양병원|요양병원제외|요양,(?:정신,)?한방병원제외)\))+$/,"");
  return s;
}
const dictionarySize=[...companyTerms.values()].reduce((n,x)=>n+x.size,0);
export const counts={companies:companyTerms.size,names:dictionarySize,axes:catalog.size,forms:terms.size};
// Only remove a rider ending if the complete remaining event is known.
const bare=s=>s.replace(/(?:보장)?(?:특별약관|특약|담보)$/,"");
function event(s){
  const title=bare(s);
  const exact=terms.get(s)||terms.get(title);
  if(exact)return exact;
  // Move a known restriction, never discard it. Both the underlying event
  // and the qualified form must be registered.
  const match=title.match(/^(.+?)(\((?:4대유사암|유사암|치아파절|초기|호르몬)(?:제외|포함)\))(.*)$/);
  if(match){
    const base=terms.get(match[1]+match[3]);
    if(base)return terms.get(base.key+match[2]);
  }
}
const facility=/^(상급종합병원|종합병원)(?:II|I)?(?:\(국립암센터,원자력병원포함\))?/;
const rootPattern=/^((?:비급여(?:\(전액본인부담포함\))?|유사|소액)?암|(?:특정)?순환계질환|심뇌혈관(?:질환)?|뇌혈관질환|허혈성?심장질환|뇌·심)(?:\((?:유사암|특정질병)제외\))?주요치료비?(?:보장)?(?:특약|담보)?/;
const separator=/^[-_·:–—/]+/;
function splitMajor(s){
  if(!s.includes("주요치료"))return;
  const body=s.replace(facility,""),match=body.match(rootPattern);
  if(!match)return;
  let root=match[1].replace("(전액본인부담포함)","").replace(/^심뇌혈관$/,"심뇌혈관질환")
    .replace(/^허혈심장/,"허혈성심장")+"주요치료비";
  let tail=body.slice(match[0].length);
  if(root==="암주요치료비"&&tail.startsWith("(유사암)")){
    root="유사암주요치료비";tail=tail.slice(5);
  }
  tail=tail.replace(/^(?:\((?:유사암제외|특정질병제외|치료별|(?:치료별)?연간?\d+회(?:한도|한)?|상급종합병원|종합병원)\))+/,"");
  return {root,tail:tail.replace(separator,"")};
}
function component(root,tail){
  const choices=families.get(root);
  if(!choices)return;
  const cancer=root.includes("암");
  let part=bare(tail).replace(/^\((.+)\)$|^\[(.+)\]$/,"$1$2");
  if(/^(유사암|소액암)/.test(part)&&!part.startsWith(root.replace(/주요치료비$/,"")))return;
  // Composite treatments must be resolved as a whole before a suffix is removed.
  const known=event(part);
  if(known?.group==="항암 치료")part=known.name.replace(/\s/g,"");
  if(cancer)part=part.replace(/^(?:유사암|소액암|암)(?=수술|중환자실)/,"")
    .replace(/^방사선/,"항암방사선").replace(/^약물/,"항암약물")
    .replace(/^항암(?:방사선약물|약물방사선)/,"항암방사선·약물");
  else{
    const disease=root.replace(/주요치료비$/,"");
    if(part.startsWith(disease))part=part.slice(disease.length);
  }
  part=part.replace(/(수술|중환자실)(?:비|급여금|보험금|료)?(?=\(|$)/,"$1")
    .replace(/치료(?:비|급여금|보험금)?(?=\(|$)/,"");
  if(part==="항암약물(호르몬제외)")part="항암약물(호르몬 제외)";
  if(part==="수술(혈전제거제외)")part="수술(혈전제거 제외)";
  return choices.get(part);
}
// An explicitly stated event can identify a branded title. A category, an
// OCR guess, the premium and the marketing name of the product cannot.
function statedEvent(r,s){
  if(!r.facts?.trigger||r.source?.ocr&&!r.reviewed||!s||s==="인식실패")return;
  const disease=compact(r.facts.diseases),trigger=compact(r.facts.trigger).replace(/시$/,"").replace(/진단확정$/,"진단");
  if(!disease||!["진단","수술","치료","입원","통원",disease+"진단",disease+"수술",disease+"치료"].includes(trigger))return;
  const name=trigger.startsWith(disease)?trigger:disease+trigger;
  if(/제외|포함|비급여|급여한|한도|지급|[0-9%]|주요|통합|특정|입원|통원|진단|수술|치료|암|상해|질병|장해|사망/.test(s))return;
  return event(name);
}
function lookup(r){
  const company=carrier(r.company),raw=compact(r.name);
  const s=spelling(company,raw);
  const parent=spelling(company,compact(r.parent||r.group));
  const named=splitMajor(s),context=splitMajor(parent);
  const bundle=named||context;
  if(bundle){
    // Never let a component fall through to the standalone event dictionary.
    const {root}=bundle;
    const tail=named?named.tail:s;
    const trigger=compact(r.facts?.trigger).replace(/시$/,"");
    const detail=component(root,tail);
    const stated=trigger&&(!r.source?.ocr||r.reviewed)&&component(root,trigger);
    const conflict=named&&context&&context.root!==root||stated&&detail&&stated!==detail;
    let item;
    if(!conflict){
      if(!tail&&stated)item=stated;
      else item=(named&&event(s))||detail||(!tail&&event(root));
    }
    return {item,s,raw,company,parent:parent||root,via:item?"상위담보 대조":"세부 담보 확인"};
  }
  const contextName=spelling(company,compact(r.parent||(schedule.test(parent)?r.group:"")));
  const match=graded(r,s,contextName);
  if(match)return {...match,s,raw,company,parent:JSON.stringify([contextName,compact(r.facts?.tier)])};
  if(r.parent||/주요치료|통합치료/.test(parent)){
    // Separate subject and event columns can describe a single registered
    // benefit. Do not discard the subject or join unrelated complete names.
    let item;
    if(parent&&!/주요치료|통합치료/.test(parent)){
      if(parent===s||event(parent)&&event(parent)===event(s))item=event(s);
      else if(/^(?:진단|수술|치료|입원|통원|후유장해|사망|산정특례)/.test(s))item=event(parent+s);
      else if(/^(진단|수술|치료|입원|통원|후유장해|사망)(?:비|보장|특약)?$/.test(parent)){
        const action=parent.replace(/(?:비|보장|특약)$/,"");
        item=s.includes(action)?event(s):event(s+action);
      }
    }
    return {s,raw,company,parent,item,via:item?"상위담보 대조":"상위담보 확인"};
  }
  const own=companyTerms.get(company);
  const exact=own?.get(raw)||own?.get(s);
  const item=exact||terms.get(raw)||event(s)||(own&&s.startsWith(company)&&event(s.slice(company.length)));
  const stated=!item&&statedEvent(r,s);
  return {item:item||stated,s,raw,company,via:exact?"보험사 사전":stated?"지급사유 대조":item?
    (terms.has(raw)?"공통 사전":"표기 변형"):"보장군 추정"};
}
export function classify(r){
  const {item,s,raw,via,parent}=lookup(r);
  const override=r.mapping;
  const axis=override?catalog.get(override.axis):item;
  const custom=override?.custom;
  const group=override?.group||axis?.group||r.group||hints.find(([re])=>re.test(s))?.[1]||"분류 미정";
  // An unverified OCR label, a source spreadsheet's short name and a
  // manually assigned category alone can never merge two source names.
  const known=!!raw&&raw!=="인식실패";
  return {group,custom,...sectionFor(axis,group),name:axis?.name||custom||r.name||"인식 실패",axis:axis?.key||"",
    key:axis?"axis:"+axis.key:custom?"custom:"+JSON.stringify([group,compact(custom)]):"raw:"+JSON.stringify([group,parent,known?raw:r.id]),
    base:axis?.base||(Number.isSafeInteger(r.amount)&&r.amount>0?r.amount/10000:1000),
    via:override?(r.recalled?"내 사전":"직접 지정"):via,
    uncertain:!known||!axis&&!override||group==="분류 미정"};
}
// Suggestions are calculated only for a row under review. A one-character
// near miss is never an automatic mapping, even with high OCR confidence.
function near(a,b){
  if(a.length>b.length)return near(b,a);
  if(b.length-a.length>1||a.length<3)return false;
  let i=0;while(i<a.length&&a[i]===b[i])i++;
  return a.slice(i+Number(a.length===b.length))===b.slice(i+1);
}
export function suggestions(r){
  const {item,s,parent}=lookup(r);
  if(parent)return item?[item]:[];
  const out=new Map();
  function propose(x){if(x)out.set(x.key,x);}
  propose(item);propose(terms.get(compact(r.label)));
  const query=s.replace(/(진단|수술|치료)(?:11|II|Ⅰ|1)$/,"$1");
  propose(terms.get(query));
  if(!item&&query.length>=3&&!/(?:진단|입원|통원|수술|치료|사망|장해|비용|특약)/.test(query)){
    // Short stems may be damaged OCR. They can suggest an event but never
    // decide whether the item is a diagnosis, treatment or operation.
    for(const action of ["진단","수술","치료"]){
      for(const [alias,v] of terms)if(alias.endsWith(action)&&near(query,alias.slice(0,-action.length))){
        propose(v);
        if(out.size>=5)return [...out.values()];
      }
    }
  }
  if(!item&&query.length<80)for(const [alias,v] of terms){
    if(near(query,alias)&&query.replace(/\D/g,"")===alias.replace(/\D/g,""))propose(v);
    if(out.size>=5)break;
  }
  return [...out.values()];
}
