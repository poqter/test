// No file, raw name, OCR text, money, terms or selected policy goes into storage.
// An account-specific, browser-local index. No network or Streamlit callbacks.
import {carrier,companyTerms} from "./insurers.mjs";
import {catalog,compact} from "./catalog.mjs";
const bytes=s=>new TextEncoder().encode(s);
const encode=b=>btoa(String.fromCharCode(...new Uint8Array(b)));
const decode=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
const hash=s=>crypto.subtle.digest("SHA-256",bytes(s));
const missing=s=>!s||/^(미확인|미기재|인식실패|확인필요|없음|-|\?)$/.test(compact(s));
export function signature(r){
  const v=r.original;
  if(!v||[v.name,r.company,r.product].some(missing))return null;
  const parts=[carrier(r.company),r.product.trim(),v.name.trim(),v.condition||"",
    v.pay||"",v.term||"",v.renew||"",v.frequency||""];
  // The same short name may occur both inside a bundle and independently.
  // Preserve existing keys for all ordinary rows.
  const parent=v.parent||r.parent||(/주요치료|통합치료/.test(compact(r.group))?r.group:"");
  if(parent)parts.push(compact(parent));
  return JSON.stringify(parts);
}
function clean(rule){
  if(!rule||typeof rule.group!=="string"||!rule.group||rule.group.length>80||rule.group==="분류 미정")return null;
  if(typeof rule.axis!=="string"||rule.axis&&!catalog.has(rule.axis))return null;
  const custom=rule.custom||"";
  if(typeof custom!=="string"||custom.length>80||custom&&rule.axis)return null;
  return {group:rule.group,axis:rule.axis,custom,insurer:companyTerms.has(rule.insurer)?rule.insurer:""};
}
export async function personal(scope,storage){
  if(!/^[\da-f]{64}$/.test(scope)||!globalThis.crypto?.subtle)throw Error("storage unavailable");
  storage??=window.localStorage;
  const prefix="hw.coverage.v1."+encode(await hash("index/"+scope))+".";
  const key=await crypto.subtle.importKey("raw",await hash("classes/"+scope),"AES-GCM",false,["encrypt","decrypt"]);
  const idFor=async r=>{
    const s=signature(r);
    return s?encode(await hash(scope+"/"+s)):null;
  };
  function list(){
    const ids=[];
    for(let i=0;i<storage.length;i++){
      const k=storage.key(i);
      if(k?.startsWith(prefix))ids.push(k.slice(prefix.length));
    }
    return ids;
  }
  async function read(id){
    const rec=storage.getItem(prefix+id);
    if(!rec)return null;
    try{
      const [iv,cipher]=rec.split(".");
      const result=await crypto.subtle.decrypt({name:"AES-GCM",iv:decode(iv),additionalData:bytes(id)},key,decode(cipher));
      return clean(JSON.parse(new TextDecoder().decode(result)));
    }catch{return null;}
  }
  async function save(r,mapping){
    const id=await idFor(r),rule=clean({...mapping,insurer:carrier(r.company)});
    if(!id||!rule)return null;
    const iv=crypto.getRandomValues(new Uint8Array(12));
    const result=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:bytes(id)},key,bytes(JSON.stringify(rule)));
    storage.setItem(prefix+id,encode(iv)+"."+encode(result));
    return id;
  }
  async function recall(rows){
    const known=new Set(list());
    if(!known.size)return 0;
    let count=0;
    for(let i=0;i<rows.length;i+=64)await Promise.all(rows.slice(i,i+64).map(async r=>{
      const id=await idFor(r);
      if(!known.has(id))return;
      const mapping=await read(id);
      if(!mapping)return;
      Object.assign(r,{mapping,ruleId:id,recalled:true});
      count++;
    }));
    return count;
  }
  const forget=id=>storage.removeItem(prefix+id);
  list();
  return {save,recall,list,read,forget,idFor,clear:()=>list().forEach(forget)};
}
