import {pdfLines,readProfile,schedule,cleanRows} from "./schedule.mjs";
const sharedDocuments=()=>import("../modules.consultation.silson_estimate.hwarang_silson_local/documents.mjs");
import {field,header,metadata,makeRow,workbook} from "./input.mjs";
import {words,locate,layout,readGrid,canvas} from "./grid.mjs";
import {norm,FAIL} from "./model.mjs";
import {companyTerms} from "./insurers.mjs";

const vendor=new URL("../modules.resources.image_to_pdf.hwarang_pdf_tools/vendor/",import.meta.url);
const loads=new Map();
export async function library(name) {
  const paths={JSZip:"jszip.min.js",PDFLib:"pdf-lib.min.js"};
  if(!loads.has(name))loads.set(name,new Promise((resolve,reject)=>{
    const s=document.createElement("script");
    s.src=new URL(paths[name],vendor).href;
    s.onload=()=>resolve(window[name]);
    s.onerror=()=>{loads.delete(name);reject(Error("asset"));};
    document.head.append(s);
  }));
  return loads.get(name);
}
function bands(tokens){
  const lines=[];
  for(const t of tokens.sort((a,b)=>(a.y+a.h/2)-(b.y+b.h/2))){
    const cy=t.y+t.h/2,l=lines.at(-1);
    if(l&&Math.abs(l.y-cy)<Math.max(t.h,l.h)*.53)l.parts.push(t);
    else lines.push({y:cy,h:t.h,parts:[t]});
  }
  for(const l of lines)l.parts.sort((a,b)=>a.x-b.x);
  return lines;
}
function anchors(parts) {
  // Only a row with both financial headings can start a table. Avoid applying
  // the full multilingual field parser to every substring of a paragraph.
  const line=norm(parts.map(t=>t.s).join(""));
  if(!/가입|금액|보험금|AMOUNT|SUMINSURED/i.test(line)||!/료|월액|월납액|PREMIUM|MONTHLY/i.test(line))return null;
  const a=[];
  for(let i=0;i<parts.length;i++){
    // A compound label may span glyphs, never an empty column gutter.
    let stop=i+1;
    while(stop<parts.length&&stop<i+10){
      const prev=parts[stop-1],next=parts[stop];
      if(next.x-prev.x-prev.w>Math.max(prev.h,next.h)*.9)break;
      stop++;
    }
    for(let j=stop;j>i;j--){
      const end=parts[j-1],s=parts.slice(i,j).map(t=>t.s).join("");
      if(!field(s))continue;
      a.push({s,x:parts[i].x,end:end.x+end.w});
      i=j-1;break;
    }
  }
  const labels=a.map(t=>t.s),h=header(labels);
  if(!h||h.premium===undefined||h.amount===undefined)return null;
  return {labels,h,cuts:a.slice(1).map((t,i)=>(t.x+a[i].end)/2)};
}
export function readTokens(tokens,source,meta){
  const rows=[],warnings=[];
  let head=null,prev=null;
  const ls=bands(tokens);
  for(const [i,l] of ls.entries()){
    const parts=l.parts,line=parts.map(t=>t.s).join(" "),s=norm(line);
    const next=anchors(parts);
    if(next){head=next;prev=null;continue;}
    if(/보험사[:：]|상품명[:：]|INSURER:|PRODUCT:|납입주기[:：]|단위[:：]/i.test(s)){
      metadata(line.replace(/\s*[:：]\s*/g,":"),meta);continue;
    }
    if(/^(?:page\d+|[-–]\d+[-–]|\d{1,4}(?:\/\d{1,4}|쪽))$/i.test(s))continue;

    if(!head)continue;
    if(/^(?:보험료)?(?:합계|소계|총계|총보험료|TOTAL)|^[※＊]/i.test(s)){head=null;prev=null;continue;}
    const {h,cuts,labels}=head;
    const values=labels.map(()=>"");
    for(const t of parts){
      const index=cuts.filter(x=>x<t.x+Math.min(t.h,t.w)*.35).length;
      values[index]+=t.s;
    }
    const name=values[h.name]||values[h.original];
    if(!values[h.amount]&&!values[h.premium]&&values.filter(Boolean).length===1){
      if(prev&&name&&l.y-prev.y<l.h*1.65){
        prev.r.name+=name;
        prev.r.original=Object.freeze({...prev.r.original,name:prev.r.name});
      }else if(name)warnings.push((i+1)+"행 확인 필요");
      continue;
    }
    if(!name&&!values[h.amount]&&!values[h.premium])continue;
    const r=makeRow(h,labels,values,{...source,row:i+1},meta);
    if(source.ocr)r.band=[Math.max(0,l.y-l.h*.75),l.h*1.5];
    rows.push(r);prev={r,y:l.y};
  }
  return {rows,warnings};
}
function nativeWords(items,view){
  const out=[];
  for(const t of items){
    if(!t.str?.trim())continue;
    const [x,y]=view.convertToViewportPoint(t.transform[4],t.transform[5]);
    const h=Math.abs(t.height)||10;
    for(const m of t.str.matchAll(/\S+/g))out.push({x:x+t.width*m.index/t.str.length,y:y-h,h,
      w:t.width*m[0].length/t.str.length,s:m[0]});
  }
  return out;
}
async function recognize(c,source,meta,read) {
  const blocks=locate(c).filter(b=>layout(b)).sort((a,b)=>a.rows[0].y0-b.rows[0].y0);
  if(blocks.length){
    const rows=[];
    const top=blocks[0].rows[0].y0,left=blocks[0].cuts[0],width=blocks[0].cuts.at(-1)-left;
    if(top>=35){
      // Header metadata only. Do not keep the surrounding screen or identity lines.
      const height=Math.min(top,Math.ceil(width*.30));
      const scale=Math.min(1.8,1900/width);
      const head=canvas(width*scale,height*scale);
      head.getContext("2d").drawImage(c,left,top-height,width,height,0,0,head.width,head.height);
      try{
        const tokens=words(await read(head,"sparse"));
        const headerLines=bands(tokens);
        const headerText=headerLines.map(l=>l.parts.map(x=>x.s).join("")).join(" ");
        const brands=new Set(headerText.match(/흥국화재|미래에셋생명|KB라이프(?:생명)?|한화생명|삼성생명|삼성화재|현대해상|DB손해보험/g));
        if(brands.size===1){
          const company=[...brands][0];
          if(meta.company&&meta.company!==company){meta.frequency="";meta.product="";}
          meta.company=company;
        }
        const cycles=new Set(headerText.match(/월납|연납|일시납|분기납/g));
        if(cycles.size===1&&/납입(?:주기|방법)|보험료/.test(headerText))meta.frequency=[...cycles][0];
        for(const {parts} of headerLines){
          const line=parts.map(x=>x.s).join("");
          if(/^보험상품명.{4,}$/.test(line)&&!meta.product)meta.product=line.replace(/^보험상품명[:：]?/,"");
        }
      }finally{head.width=head.height=0;}
    }
    for(const b of blocks){
      const parsed=await readGrid(c,b,layout(b),read,source,meta);
      for(const row of parsed){row.source.row=rows.length+1;rows.push(row);}
    }
    return {rows,warnings:["표 구조로 읽은 자료입니다. 보험사·상품·납입주기 및 금액을 확인해 주세요."]};
  }
  const scale=Math.min(3,Math.max(1,1400/c.width),2600/Math.max(c.width,c.height));
  const out=canvas(c.width*scale,c.height*scale);
  try{
    const ctx=out.getContext("2d");
    ctx.fillStyle="#fff";ctx.fillRect(0,0,out.width,out.height);
    ctx.drawImage(c,0,0,out.width,out.height);
    const parse=async mode=>readTokens(words(await read(out,mode)),{...source,ocr:true},{...meta});
    let table=await parse("sparse");
    const usable=t=>t.rows.filter(r=>r.name!==FAIL&&r.premium!==FAIL&&r.amount!==FAIL).length;
    if(!table.rows.length||usable(table)<table.rows.length){
      const alternate=await parse("block");
      if(usable(alternate)>usable(table)&&alternate.rows.length>=table.rows.length)table=alternate;
    }
    for(const r of table.rows){
      if(!r.band)continue;
      const [y,h]=r.band;
      const strip=canvas(out.width,Math.min(out.height-y,h));
      strip.getContext("2d").drawImage(out,0,-y);
      r.snippet=await new Promise(resolve=>strip.toBlob(resolve,"image/png"));
      strip.width=strip.height=0;
      delete r.band;
    }
    if(!table.rows.length)table.warnings.push("인식 실패 · 표 머리글과 금액이 보이는 원본을 첨부해 주세요.");
    return table;
  }finally{out.width=out.height=0;}
}
async function imagePage(file,source,meta,read){
  const bitmap=await createImageBitmap(file);
  try{
    const scale=Math.min(1,4000/Math.max(bitmap.width,bitmap.height));
    const c=canvas(bitmap.width*scale,bitmap.height*scale);
    try{
      const ctx=c.getContext("2d");ctx.fillStyle="#fff";ctx.fillRect(0,0,c.width,c.height);
      ctx.drawImage(bitmap,0,0,c.width,c.height);
      return await recognize(c,source,meta,read);
    }finally{c.width=c.height=0;}
  }finally{bitmap.close();}
}
// A selectable title can sit above a scanned schedule. Look for actual PDF
// drawing operations before treating a text page as explanatory material.
function decorativeImage(page,matrix){
  // Only isolated, small marks in a margin can be treated as branding.
  const [a,b,c,d,x,y]=matrix,[x0,y0,x1,y1]=page.view;
  const w=x1-x0,h=y1-y0;
  if(Math.abs(a)+Math.abs(c)>w*.17||Math.abs(b)+Math.abs(d)>h*.065)return false;
  const cy=y+(b+d)/2;
  return cy<y0+h*.1||cy>y1-h*.1;
}
async function explanatory(page,native){
  const s=norm(native.map(t=>t.s).join(""));
  if(s){
    if(/[\uFFFD\uE000-\uF8FF\x00-\x08]/.test(s))return false;
    if(!/가입제안서|가입설계서|보험설계서|안내문|유의사항|유의할사항|약관|주의사항|목차|청약철회|보험계약자보호|알릴의무|개인정보|상품설명서|보험금청구|해지환급금예시|해약환급금예시|tableofcontents|disclaimer/i.test(s))return false;
    if(/담보명|가입담보|특약명|보장명|보장항목|보험가입금액|가입금액|보장금액|납기[·/]?만기|월납보험료|월보험료|PREMIUM|AMOUNT|COVERAGE|RIDER/i.test(s))return false;
    // A priced example in an instructions paragraph is not sufficient reason
    // to rasterize it. The operator check below still catches image overlays.
  }
  try{
    const {OPS,Util}=await import(new URL("pdf.min.mjs",vendor));
    const {fnArray,argsArray}=await page.getOperatorList();
    const images=new Set(Object.entries(OPS).filter(([k])=>/^paint(?:Inline)?Image/.test(k)).map(([,op])=>op));
    const stack=[];
    let paths=0,matrix=[1,0,0,1,0,0],marks=0;
    for(let i=0;i<fnArray.length;i++){
      const op=fnArray[i];
      if(op===OPS.save)stack.push(matrix);
      if(op===OPS.restore)matrix=stack.pop();
      if(op===OPS.transform)matrix=Util.transform(matrix,argsArray[i]);
      if(op===OPS.paintFormXObjectBegin||op===OPS.beginGroup)return false;
      if(images.has(op)){
        if(!s||op!==OPS.paintImageXObject||++marks>2||!decorativeImage(page,matrix))return false;
      }
      if(op===OPS.constructPath)paths+=argsArray[i]?.[0]?.length||1;
      // Glyph outlines and ruled forms are ambiguous. Blank pages must be
      // genuinely blank, not pages with an unreadable text layer.
      if(paths>70||!s&&(paths||op===OPS.showText||op===OPS.showSpacedText||op===OPS.shadingFill))return false;
    }
    return true;
  }catch{return false;}
}
async function scanPage(page,source,meta,read,signal,table){
  const view=page.getViewport({scale:1});
  const vp=page.getViewport({scale:Math.min(3,2500/Math.max(view.width,view.height))});
  const c=canvas(vp.width,vp.height);
  const task=page.render({canvasContext:c.getContext("2d"),viewport:vp});
  const stop=()=>task.cancel();
  signal.addEventListener("abort",stop,{once:true});
  try{
    await task.promise;
    const scanned=await recognize(c,source,meta,read);
    return scanned.rows.length||!table.rows.length?scanned:table;
  }finally{signal.removeEventListener("abort",stop);c.width=c.height=0;}
}
const notProposal=/^(?:보험금청구서|진료비(?:계산서|영수증)|개인정보처리동의서|보험약관|보험금청구안내|청구서류안내)$/;
const explicit=/가입담보요약|담보가입현황|가입담보리스트|계약사항|가입내역|가입설계|가입제안서|상품제안서|보험종류|주계약|보험의종류|특약명|보장명|보장보험료/;
const priceHeader=/가입금액|가입보험금액|보험금액|보장금액|AMOUNT|SUMINSURED/i;
const rowSignal=/보험료|월납액|PREMIUM|MONTHLY/i;
// Only a verified issuer and an ordinal are cached for the lifetime of this
// component. A hint never overrides page order or the current document's fields.
const hints=new Map();
async function claimCover(page,read,signal){
  const width=page.getViewport({scale:1}).width;
  const vp=page.getViewport({scale:Math.min(2.6,1300/width)});
  const strip=canvas(vp.width,Math.ceil(vp.height*.19));
  const task=page.render({canvasContext:strip.getContext("2d"),viewport:vp});
  const cancel=()=>task.cancel();
  signal.addEventListener("abort",cancel,{once:true});
  try{
    await task.promise;
    const s=norm(words(await read(strip,"sparse")).map(t=>t.s).join(""));
    return /보험금청구서|보험금청구용|보험금청구안내|진료비계산서|진료비영수증/.test(s)&&!/가입제안|가입설계|담보명|가입금액/.test(s);
  }finally{strip.width=strip.height=0;signal.removeEventListener("abort",cancel);}
}
async function proposal(pdf,source,signal,progress,preview){
  const meta={},pages=[],notes=[],scans=[];
  let carry,started=false,closed=false,found=false,sum=0,firstPage,prior,verified=false;
  for(let p=1;p<=pdf.numPages;p++){
    signal.throwIfAborted();
    progress(p,pdf.numPages,p<=5?"가입 목록 찾는 중":p<=10?"앞쪽 표 확인 중":"이어지는 표 확인 중");
    const origin={...source,page:p,document:true};
    let page;
    try{
      page=prior?.p===p?await prior.promise:null;
      page??=await pdf.getPage(p);
      const view=page.getViewport({scale:1});
      const native=nativeWords((await page.getTextContent()).items,view);
      signal.throwIfAborted();
      const ls=pdfLines(native),text=ls.map(l=>l.v).join("");
      if(p===1&&ls.some(l=>notProposal.test(l.v))&&!/가입제안서|가입설계서|가입담보|보험가입금액/.test(text)){
        return {pages:[],scans:[],notes:[],warnings:["약관 또는 청구 자료입니다. 가입설계서를 확인해 주세요."]};
      }
      if(!started||ls.some(l=>/^(보험사|INSURER|상품명|PRODUCT)[:：]/i.test(l.v)))readProfile(ls,meta,p===1);
      if(!prior&&!started&&hints.has(meta.company)){
        const hint=hints.get(meta.company);
        if(hint>p&&hint<=Math.min(10,pdf.numPages))prior={p:hint,promise:pdf.getPage(hint).catch(()=>null)};
      }
      const example=ls.some(l=>/^(?:(?:가입|보험료|보험금|가입금액|보험료계산|보험료산출|가입조건|가입설계|보장내용|설계)예시|예시보험료|예시기준|가상사례)(?:$|[(※:])/.test(l.v.replace(/^[■◆●▶\[]/,"")))&&
        !ls.some(l=>/^(?:계약사항|실제가입내역|가입담보요약|가입담보리스트)$/.test(l.v));
      if(example){notes.push(p);carry=null;continue;}
      const possible=priceHeader.test(text)&&rowSignal.test(text);
      let table;
      if(possible||carry)table=schedule(ls,origin,meta,carry,view);
      if(!table?.rows.length&&possible&&!ls.some(l=>/피보험자|가입자명|고객명|성명|계약자명|보종코드|예시기준|경과기간|해약환급금예시/.test(l.v))&&(!started||ls.some(l=>/보험사|회사명|INSURER|COMPANY|보장조건|갱신여부/i.test(l.v)))){
        const fallback=cleanRows(readTokens(native,origin,{...meta}));
        if(fallback.rows.some(r=>typeof r.amount==="number"&&typeof r.premium==="number"))
          table={...fallback,rows:fallback.rows.filter(r=>typeof r.premium==="number"&&r.name!==FAIL)};
      }
      carry=table?.continuation;
      if(table?.rows.length){
        started=true;firstPage??=p;
        table=cleanRows(table);
        sum+=table.rows.reduce((s,r)=>s+(typeof r.premium==="number"?r.premium:0),0);
        verified=typeof table.total==="number"&&table.total===sum&&!table.warnings.length;
        if(typeof table.total==="number"&&table.total!==sum){
          table.warnings.push("목록 합계와 원문 보험료가 다릅니다. 할인·적립보험료와 누락 여부를 확인해 주세요.");
          for(const r of [...pages.flatMap(v=>v.table.rows),...table.rows])r.verifyTotal=true;
        }
        closed=!!table.closed;
        found=found||explicit.test(text);
        pages.push({p,table});preview(table.rows);
      }else{
        const cover=p<=2&&!possible&&/가입(?:제안서|안내서|설계서)|상품제안서/.test(text)&&text.length>70;
        const sparse=(!cover&&(text.length<200||(!possible&&text.length<600&&/가입시유의사항|보험계약시주의/.test(text))))||/[\uFFFD\uE000-\uF8FF]/.test(text);
        if(sparse&&!(await explanatory(page,native)))scans.push({origin,meta:{...meta}});
        else notes.push(p);
        if(started&&!sparse&&text.length>150&&!possible&&
           /보장내용|보험금지급|해[약지]환급금|유의사항|설명서|약관|지급사유/.test(text))closed=true;
      }
      if(verified&&companyTerms.has(meta.company)&&!pages.some(v=>v.table.warnings.length)&&firstPage<=10){
        if(hints.size>=64)hints.clear();
        hints.set(meta.company,firstPage);
      }
      if(closed&&found&&started&&pdf.numPages>10&&
        (verified||!possible&&!table?.rows.length&&!pages.some(v=>v.table.warnings.length)))break;
    }catch{
      signal.throwIfAborted();
      scans.push({origin,meta:{...meta}});
    }finally{page?.cleanup();}
  }
  const paid=pages.flatMap(x=>x.table.rows);
  if(paid.length){
    const first=paid[0];
    if(typeof meta.due==="number"&&first.monthly)first.due=meta.due;
    if(typeof meta.savings==="number")first.savings=meta.savings;
  }
  return {pages,notes,scans,meta,warnings:[]};
}

export async function importFiles(files,serial,signal,progress,preview=()=>{}) {
  const results=Array.from(files,()=>({pages:[],scans:[],notes:[],warnings:[]}));
  let shared,session,next=0;
  const read=(c,mode)=>shared.tableTsv(c,signal,session,mode);
  const sourceFor=i=>({file:"자료 "+(serial+i+1),fileId:serial+i,localName:files[i].name});
  const first=async()=>{
    while(next<files.length){
      const i=next++,file=files[i],source=sourceFor(i);
      const report=(p,total,stage)=>progress(i+1,p,total,stage);
      signal.throwIfAborted();report(1,1,"자료 열기");
      let pdf;
      try{
        if(file.size>64*1024*1024){results[i].warnings.push("64MB 이하로 나누어 주세요.");continue;}
        if(/\.xlsx$/i.test(file.name)){
          const table=await workbook(file,source,await library("JSZip"));
          results[i].pages.push({p:1,table});preview(table.rows);continue;
        }
        shared??=await sharedDocuments();
        if(!/\.webp$/i.test(file.name))pdf=await shared.openFile(file);
        if(!pdf){results[i].image=true;continue;}
        results[i]=await proposal(pdf,source,signal,report,preview);
      }catch{signal.throwIfAborted();results[i].warnings.push("파일 형식이나 암호 설정을 확인해 주세요.");}
      finally{await pdf?.destroy();}
    }
  };
  try{
    await Promise.all(Array.from({length:Math.min(files.length,3)},first));
    // The OCR worker is shared and serial. Never retain raster pages or open
    // documents while another attachment is being recognized.
    for(const [i,batch] of results.entries()){
      signal.throwIfAborted();
      if(!batch.image&&!batch.scans.length)continue;
      session??=shared.ocrSession();
      let pdf;
      try{
        if(batch.image){
          progress(i+1,1,1,"이미지 인식");
          const table=cleanRows(await imagePage(files[i],{...sourceFor(i),page:1},{},read));
          batch.pages.push({p:1,table});preview(table.rows);continue;
        }
        pdf=await shared.openFile(files[i]);
        for(const [j,{origin,meta}] of batch.scans.entries()){
          signal.throwIfAborted();
          const p=origin.page;
          progress(i+1,p,pdf.numPages,"이미지 인식 "+(j+1)+" / "+batch.scans.length);
          let page;
          try{
            page=await pdf.getPage(p);
            if(p===1&&!batch.pages.length&&batch.scans.length===pdf.numPages&&await claimCover(page,read,signal)){
              batch.warnings.push("보험금 청구서로 감지되어 이미지 처리를 멈췄습니다. 가입제안서를 확인해 주세요.");
              break;
            }
            const table=cleanRows(await scanPage(page,origin,meta,read,signal,{rows:[],warnings:[]}));
            batch.pages.push({p,table});preview(table.rows);
          }catch{signal.throwIfAborted();batch.warnings.push(p+"쪽 이미지 확인 필요");}
          finally{page?.cleanup();}
        }
      }catch{signal.throwIfAborted();batch.warnings.push("이미지 인식 실패");}
      finally{await pdf?.destroy();}
    }
    const rows=[],warnings=[],notes=[];
    for(const [i,batch] of results.entries()){
      const file=sourceFor(i).file;
      const warn=s=>warnings.push(file+" · "+s);
      batch.warnings.forEach(warn);
      if(!batch.pages.some(v=>v.table.rows.length)&&!batch.warnings.length)warn("가입금액과 보험료가 있는 특약 표를 확인해 주세요.");
      for(const {p,table} of batch.pages.sort((a,b)=>a.p-b.p)){
        rows.push(...table.rows);
        for(const w of table.warnings)warn(p+"쪽 · "+w);
      }
      if(batch.notes.length)notes.push({file,pages:batch.notes});
    }
    signal.throwIfAborted();
    return {rows,warnings,notes};
  }finally{shared?.closeOcr(session);}
}
