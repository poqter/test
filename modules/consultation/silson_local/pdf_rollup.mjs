import { amount, extractReceipt, fields } from "./rules.mjs";
import { estimateVisit } from "./visits.mjs";

export function pageCandidate(text) {
  const lines=text.normalize("NFKC").split("\n").map(l=>l.trim()).filter(Boolean);
  const header=lines.slice(0,6).join("").replace(/\s+/g,"");
  if (/^(?:.{0,22})(?:진료비세부산정내역|진료비세부내역|진료비상세내역|개인정보처리동의서|보험금청구서|진단서)(?:서)?/.test(header))
    return {kind:"nonreceipt"};
  const v=extractReceipt(text);
  if(!Object.keys(fields).some(k=>v[k]!==null))return {kind:"unread"};
  if(["covered","full","private"].some(k=>v[k]===null))return {kind:"unread"};
  const values=Object.fromEntries(Object.entries(v).map(([k,n])=>[k,n===null?"":String(n)]));
  // Require one labelled day and institution before drawing any automatic
  // distinction. Use date+institution conservatively; two records with that
  // key might be reissues or multiple visits and require investigation.
  const dates=new Set(), hospitals=new Set();
  for(const line of lines){
    const d=line.match(/^(?:진료일자|진료일|진료일시)\s*[:：]?\s*(20\d\d)[.\-/년 ]+(\d{1,2})[.\-/월 ]+(\d{1,2})(?:일)?\s*$/);
    if(d){
      const m=Number(d[2]),day=Number(d[3]),year=Number(d[1]);
      const date=new Date(Date.UTC(year,m-1,day));
      if(date.getUTCMonth()===m-1&&date.getUTCDate()===day)dates.add(date.toISOString().slice(0,10));
    }
    const h=line.match(/^(?:요양기관명|의료기관명|병원명)\s*[:：]\s*([가-힣A-Za-z0-9 ()·]{3,60})$/);
    if(h)hospitals.add(h[1].replace(/\s/g,"").toLowerCase());
  }
  let identity=dates.size===1&&hospitals.size===1 ? JSON.stringify([[...dates][0],[...hospitals][0]]) : null;
  return {kind:"candidate", values, identity};
}

export function summarizePdf(p,pages,{confirmDistinct=false,confirmScan=false,visit="",hospital="",deductible="",cap=null}={}) {
  const byKey=new Map();
  for(const page of pages)if(page.kind==="candidate"&&page.identity)byKey.set(page.identity,(byKey.get(page.identity)||0)+1);
  let paid=0,payout=0,included=0,skipped=0,unread=0,duplicates=0,blocked=0,needsScan=0,needsDistinct=0;
  const needs=new Set();
  for(const page of pages){
    if(page.kind==="nonreceipt"){skipped++;continue;}
    if(page.kind==="duplicate"){duplicates++;continue;}
    if(page.kind!=="candidate"){unread++;continue;}
    if(page.identity&&byKey.get(page.identity)>1){blocked++;continue;}
    if(page.scanned&&!confirmScan){needsScan++;continue;}
    if(!page.identity&&!confirmDistinct){needsDistinct++;continue;}
    const values={...page.values,visit:page.values.visit||visit,hospital:page.values.hospital||hospital,deductible,cap:""};
    const r=estimateVisit(p,values);
    if(r.payout===undefined){
      if(r.missing)for(const k of r.missing)needs.add(k);
      blocked++;continue;
    }
    paid+=r.paid;payout+=r.payout;included++;
  }
  if(cap!==null)payout=Math.min(cap,payout);
  return {paid,payout,included,skipped,unread,duplicates,blocked,needsScan,needsDistinct,needs:[...needs]};
}
export async function pixelDigest(canvas) {
  if(!crypto.subtle)return null;
  const small = document.createElement("canvas");
  small.width=192;small.height=272;
  const ctx=small.getContext("2d",{willReadFrequently:true});
  ctx.fillStyle="#fff";ctx.fillRect(0,0,192,272);
  ctx.drawImage(canvas,0,0,192,272);
  const bytes=ctx.getImageData(0,0,192,272).data;
  const digest=await crypto.subtle.digest("SHA-256",bytes);
  small.width=small.height=0;
  return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
}
