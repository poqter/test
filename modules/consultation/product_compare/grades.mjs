import {compact,gradeTitle,catalog,grades} from "./catalog.mjs";

const roman=["","I","II","III","IV","V","VI","VII","VIII"];
export const schedule=/[0-9IV]종|종수술|수술종별/;
const ordinal=s=>s.replace(/([IV]+)(?=종|[~∼〜–—-])/g,(v,k)=>roman.indexOf(k)>0?String(roman.indexOf(k)):v);
const decoration=/\((?:경증간편가입|간편가입|간편고지|건강고지형|갱신형|비갱신형|무배당|수술(?:1회|회)?당|매회(?:지급)?|(?:연간?|보험연도당|최초|동일질병당)\d+회(?:한도|한)?)\)/g;
// Parse complete labels, never fuzzy-match a number. A Roman suffix on
// 수술비 is a version, whereas a Roman numeral preceding 종 is a grade.
export function graded(r,s,parent){
  const field=compact(r.facts?.tier);
  if(!schedule.test(s)&&!schedule.test(parent)&&!(field&&/수술/.test(s+parent)))return;
  const causes=new Set(),ends=new Set(),tiers=new Set();
  const unknown={via:"수술 종별 확인"};
  let operation=false;
  if(field){
    const match=ordinal(field.replace(/([IV]+)$/, "$1종")).match(/^제?([1-8])종?$/);
    if(!match)return unknown;
    tiers.add(+match[1]);
  }
  for(let label of [parent,s]){
    if(!label)continue;
    if(label==="인식실패")return unknown;
    label=ordinal(label.replace(decoration,"").replace(/,연간?\d+회한(?:도)?(?=\))/g,"").replace(/^신(?=질병|상해|재해|[1(]|수술)/,""))
      .replace(/(수술비?)(?:VIII|VII|VI|IV|V|III|II|I)Q?(?=[(\[·:_-]|$)/g,"$1")
      .replace(/제?1종?[~∼〜–—-]제?([3578])종/g,(_,end)=>{ends.add(+end);return "";})
      .replace(/제?([1-8])종/g,(_,tier)=>{tiers.add(+tier);return "";})
      .replace(/(?:질병[·,및/+]?상해|상해[·,및/+]?질병|질병[·,및/+]?재해|재해[·,및/+]?질병|질병|상해|재해)/g,cause=>{
        causes.add(cause.length===2?cause:cause.includes("상해")?"질병·상해":"질병·재해");return "";
      })
      .replace(/\)(?:보장)?(?:특별약관|특약|담보)(?=\(|\[|$)/g,")")
      .replace(/종?수술(?:비|급여금|보험금|자금)?(?:보장)?(?:특별약관|특약|담보)?/g,()=>{operation=true;return "";})
      .replace(/[()[\],·:_–—-]/g,"");
    if(label)return unknown;
  }
  if(!operation||(!tiers.size&&!ends.size)||tiers.size>1||ends.size>1||causes.size>1)return unknown;
  const [cause=""]=causes,[end=5]=ends,[tier=0]=tiers;
  if(tier>end)return unknown;
  const item=catalog.get(compact(gradeTitle(cause,end,tier)));
  return {item,via:"수술 종별 대조"};
}
export function sectionFor(axis,group){
  const grade=grades.get(axis?.key);
  if(grade)return {section:(grade.cause||"원인 미표기")+" 종수술"+(grade.end===5?"":" · 1~"+grade.end+"종"),order:grade.tier};
  const major=axis?.name?.match(/^(.+?주요\s*치료)(?:비)?(?: · |$|\(치료별\))/);
  if(major)return {section:compact(major[1])+"비",order:axis.name.includes(" · ")?1:0};
  return {section:group,order:0};
}
