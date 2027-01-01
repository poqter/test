// Only claim a difference for the stated dimension. Multiple incompatible
// periods, partial lists and unverified OCR are not evidence of superiority.
import {compact,grades} from "./catalog.mjs";

const incomplete=/(?:미확인|미기재|확인필요|약관|인식실패|추정|[?*…]|^-$|기타|등$|포함|제외|일부|외\d+)/;
const count=/(치료별|수술별|질병별|동일질병당|수술당|사고당)?(연간|연|보험연도당|매년|최초|월간|월|보험기간중|통산|평생)?(\d{1,4})회(?:한도|한|까지)?/;
function frequency(value){
  const m=value.match(count);
  if(!m||m[0]!==value||!+m[3])return;
  const period=({연간:"연",매년:"연",월간:"월"})[m[2]]||m[2]||"";
  return {unit:(m[1]||"")+period,value:+m[3],text:[m[1],period,+m[3]+"회"].filter(Boolean).join(" ")};
}
function readTimes(r){
  const values=new Map();
  const add=v=>{
    if(!v)return;
    if(v==="매회지급")v="매회";
    const f=frequency(v);
    values.set(f?.text||v,f);
  };
  add(compact(r.facts?.times));
  const notes=compact(r.notes??r.condition);
  if(frequency(notes)||/^(매회(?:지급)?|수술당|수술1회당|무제한|횟수제한없음)$/.test(notes))add(notes);
  else if(r.notes&&/\d+회|매회|수술당/.test(notes))add(notes);
  for(const raw of [r.parent,r.name]){
    for(const token of compact(raw).split(/[()[\],_:·]/)){
      if(frequency(token)||/^(매회(?:지급)?|수술당|수술1회당|무제한|횟수제한없음)$/.test(token))add(token);
      else if(/\d+회/.test(token))add(token);
    }
  }
  const [text,f]=values.entries().next().value||[];
  return {conflict:values.size>1,frequency:values.size===1?f:null,
    text:values.size>1?"횟수 원문 대조":text||""};
}
function days(v){
  const m=v.match(/^(\d{1,5})(일|개월|년)$/);
  if(m)return {value:-Number(m[1]),unit:m[2]};
  if(v==="없음"||v==="면책없음"||v==="감액없음")return {value:0,unit:""};
}
// Ranges are expanded only at the same three-character classification
// level within a single letter. Do not infer hierarchies from code prefixes.
function list(s,kind){
  if(!s||incomplete.test(s)||s.length>450)return;
  if(kind==="except"&&s==="없음")return new Set();
  if(/없음|제한|전체|무관|해당없|불명|^X$/.test(s))return;
  const tokens=s.split(/[,，、·/+;]/),out=new Set();
  for(const t of tokens){
    if(kind==="kcd"){
      const m=t.match(/^([A-Z])(\d\d)[~∼-]([A-Z])(\d\d)$/);
      if(m&&m[1]===m[3]&&+m[2]<=+m[4]){
        for(let i=+m[2];i<=+m[4];i++)out.add(m[1]+String(i).padStart(2,"0"));
      }else if(/^[A-Z]\d\d(?:\.\d{1,2})?$/.test(t))out.add(t);
      else return;
    }else if(/^[가-힣A-Z0-9]{2,28}$/.test(t))out.add(t);
    else return;
  }
  return out;
}
// Compare known notational variants as sets, retaining the original text.
export function criterion(key,raw){
  const v=compact(raw);
  if(key==="times")return frequency(v)?.text||v;
  if(["kcd","diseases","except","facility"].includes(key)){
    const entries=list(v,key);
    if(entries?.size)return [...entries].sort().join(",");
  }
  return v;
}
function numeric(band,values,label){
  if(values.some(x=>!x)||new Set(values.map(v=>v.unit).filter(Boolean)).size>1)return;
  const best=Math.max(...values.map(v=>v.value));
  if(values.every(v=>v.value===best))return;
  values.forEach((v,i)=>{if(v.value===best)band[i].strengths.push(label);});
}
function broader(band,key,label){
  const sets=band.map(c=>list(compact(c.r.facts?.[key]),key));
  if(sets.some(s=>!s))return;
  sets.forEach((a,i)=>{
    const includes=b=>[...b].every(x=>a.has(x));
    const subset=b=>[...a].every(x=>b.has(x));
    if(sets.every(key==="except"?subset:includes)&&sets.some(b=>a.size!==b.size))
      band[i].strengths.push(label);
  });
}
export function compareScope(group,active){
  const surgical=grades.has(group.axis);
  const verified=r=>r.facts?.schedule&&!incomplete.test(compact(r.facts.schedule))&&compact(r.facts.schedule)!=="없음";
  for(const c of group.cells){
    c.strengths=[];c.times=readTimes(c.r);
    const f=c.r.facts||{};
    const restrictions=["waiting","reduction","except"].flatMap((key,i)=>
      f[key]&&compact(f[key])!=="없음"?[["면책 ","감액 ","제외 "][i]+f[key]]:[]);
    c.evidence=[c.times.text,surgical?(verified(c.r)?f.schedule:"수술분류표 확인"):"",
      ...restrictions,f.kcd,f.facility].filter(Boolean).join(" · ");
  }
  if(active.length<2)return [];
  const fields=[];
  if(active.some(c=>c.times.conflict))fields.push("횟수 원문");
  if(active.every(c=>c.times.text)&&new Set(active.map(c=>c.times.text)).size>1)fields.push("횟수·한도");
  if(surgical&&active.some(c=>!verified(c.r)))fields.push("수술분류표 확인");
  if(group.uncertain||!group.axis||new Set(active.map(c=>c.p)).size!==active.length||
     active.some(c=>c.r.source?.ocr&&!c.r.reviewed||c.r.mapping||c.p.company==="미확인"||c.times.conflict))return fields;
  if(surgical&&new Set(active.map(c=>compact(c.r.facts?.schedule)).filter(Boolean)).size>1)return fields;
  const rates=active.map(c=>c.times.frequency);
  if(rates.every(f=>f?.unit))numeric(active,rates,"지급 횟수 더 많음");
  for(const [key,label] of [["waiting","면책기간 더 짧음"],["reduction","감액기간 더 짧음"]]){
    numeric(active,active.map(c=>days(compact(c.r.facts?.[key]))),label);
  }
  for(const [key,label] of [["kcd","질병코드 범위 더 넓음"],["diseases","대상 질병 더 많음"],
    ["facility","명시된 의료기관 더 많음"],["except","제외 항목 더 적음"]])broader(active,key,label);
  return fields;
}
