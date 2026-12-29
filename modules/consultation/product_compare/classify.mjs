import {compact,catalog,terms} from "./catalog.mjs";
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
  let s=raw.replace(/^(?:\(무\)|무배당|\(간편\)|\[갱신형\]|\(갱신형\)|\(비갱신형\))+/,"")
    .replace(/(?:무배당|최초계약|\(갱신형\)|\(비갱신형\)|\(\d+년갱신\))+$/,"");
  if(company==="KB라이프"){
    s=s.replace(/^\(간편\d+(?:\.\d+){2}\)/,"")
      .replace(/\((?:해약환급금미지급형|계약자적립액미지급형|납입면제형)\)/g,"");
  }
  if(company==="미래에셋생명"){
    s=s.replace(/특약W(?=\(|\[|$)/g,"특약").replace(/\[해약환급금이없는유형\]|\[W\]/g,"");
  }
  if(company==="흥국화재"){
    s=s.replace(/\(건강고지형\)$/,"").replace(/^근골격계통합치료비_/,"")
      .replace(/^상급종합병원\(국립암센터,원자력병원포함\)(?=암주요치료비)/,"")
      .replace(/^상급종합병원II암주요치료비IV\(유사암제외\)_/,"")
      .replace(/^순환계질환\(특정질병제외\)주요치료비VI_/,"순환계질환");
  }
  if(company==="라이나생명")s=s.replace(/^라이나다이렉트/,"");
  if(company==="신한라이프")s=s.replace(/^\(N\)/,"");
  // Explicit version suffixes are display variants, not payout tiers.
  s=s.replace(/(진단비?|수술비?|치료비?|납입지원보장)(?:VIII|VII|VI|IV|V|III|II|I)(?=특약|\(|$)/g,"$1");
  s=s.replace(/\(치아파절포함,연간1회한\)$/,"(치아파절포함)");
  // Keep exclusions affecting the insured event in the lookup key.
  s=s.replace(/(?:\((?:최초1회한?|수술당|매회|(?:치료별)?연간\d+(?:회한?|일(?:한도|이상)|천만원한도)|1일이상\d+일한도|1일당\d+시간이상|급여,연간\d+회한|감액없음|상급종합병원(?:플러스)?|종합병원|요양병원|요양병원제외|요양,(?:정신,)?한방병원제외)\))+$/,"");
  return s;
}
const dictionarySize=[...companyTerms.values()].reduce((n,x)=>n+x.size,0);
export const counts={companies:companyTerms.size,names:dictionarySize,axes:catalog.size,forms:terms.size};
function lookup(r){
  const company=carrier(r.company),raw=compact(r.name);
  const s=spelling(company,raw);
  const own=companyTerms.get(company);
  const exact=own?.get(raw)||own?.get(s);
  const item=exact||terms.get(raw)||terms.get(s);
  return {item,s,raw,company,via:exact?"보험사 사전":item?(s===raw?"공통 사전":"표기 변형"):"보장군 추정"};
}
export function classify(r){
  const {item,s,raw,via}=lookup(r);
  const override=r.mapping;
  const axis=override?catalog.get(override.axis):item;
  const custom=override?.custom;
  const group=override?.group||axis?.group||r.group||hints.find(([re])=>re.test(s))?.[1]||"분류 미정";
  // An unverified OCR label, a source spreadsheet's short name and a
  // manually assigned category alone can never merge two source names.
  const known=!!raw&&raw!=="인식실패";
  return {group,custom,name:axis?.name||custom||r.name||"인식 실패",axis:axis?.key||"",
    key:axis?"axis:"+axis.key:custom?"custom:"+JSON.stringify([group,compact(custom)]):"raw:"+JSON.stringify([group,known?raw:r.id]),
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
  const {item,s}=lookup(r);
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
