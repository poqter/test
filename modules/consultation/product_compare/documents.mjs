const sharedDocuments=()=>import("../modules.consultation.silson_estimate.hwarang_silson_local/documents.mjs");
import {field,header,metadata,makeRow,workbook} from "./input.mjs";
import {words,locate,layout,readGrid,canvas} from "./grid.mjs";
import {norm,FAIL} from "./model.mjs";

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
    if(next){head=next;meta.head=head;prev=null;continue;}
    if(/보험사[:：]|상품명[:：]|INSURER:|PRODUCT:|납입주기[:：]|단위[:：]/i.test(s)){
      metadata(line.replace(/\s*[:：]\s*/g,":"),meta);continue;
    }
    if(/^(?:page\d+|[-–]\d+[-–]|\d{1,4}(?:\/\d{1,4}|쪽))$/i.test(s))continue;
    if(!head&&meta.head&&/\d[,.\d]*(?:원|만|$|\s)/.test(line)&&!/계약자|주민|피보험자|생년|발행|주소|번호/.test(s))head=meta.head;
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
    const parse=async mode=>readTokens(words(await read(out,mode)),{...source,ocr:true},{...meta,head:null});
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
    // Keep continuations without headings, including plain unformatted numbers.
    if(/\d[\d,.]*[만억천]?원|\d,\d{3}|\d+년납|\d+세만기/.test(s))return false;
    if(bands(native).some(l=>l.parts.filter(t=>/^\d[\d,.]*$/.test(t.s)).length>=2&&!/^\d+\/\d+$/.test(l.parts.map(t=>t.s).join(""))))return false;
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
async function inspectPage(page,source,meta){
  const view=page.getViewport({scale:1});
  const content=await page.getTextContent().catch(()=>null);
  const native=nativeWords(content?.items||[],view);
  const table=readTokens(native,source,meta);
  if(table.rows.some(r=>r.premium!==FAIL&&r.amount!==FAIL))return {table};
  if(content&&!table.rows.length&&await explanatory(page,native))return {note:true};
  return {scan:true,table};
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
// Keep page order for metadata, export and corrections. Never retain PDF
// canvases for the whole document. Only uncertain pages get rasterized.
async function proposal(pdf,source,signal,read,progress,add,preview){
  const pages=[],meta={};
  let pending=0;
  for(let p=1;p<=pdf.numPages;p++){
    signal.throwIfAborted();
    progress(p,pdf.numPages,"문서 확인");
    const origin={...source,page:p};
    let page,entry;
    try{
      page=await pdf.getPage(p);
      entry=await inspectPage(page,origin,meta);
    }catch{signal.throwIfAborted();entry={scan:true,table:{rows:[],warnings:[]}};}
    finally{page?.cleanup();}
    if(entry.scan)pending++;
    else if(entry.table)preview(entry.table.rows);
    pages.push({...entry,origin,meta:{...meta}});
  }
  let current={},recheck=false,index=0;
  const notes=[];
  for(const entry of pages){
    signal.throwIfAborted();
    const {origin}=entry,p=origin.page,label=source.file+" "+p+"쪽";
    let page;
    try{
      // A preceding scanned header may supply a missing insurer, cycle or
      // product. Re-evaluate text only if that context actually changed.
      let result=entry;
      if(recheck){
        page=await pdf.getPage(p);
        result=await inspectPage(page,origin,current);
      }else current=entry.meta;
      if(result.note){notes.push(p);continue;}
      let table=result.table;
      if(result.scan){
        progress(p,pdf.numPages,"이미지 인식 "+(++index)+" / "+Math.max(pending,index));
        page??=await pdf.getPage(p);
        const before={...current};
        table=await scanPage(page,origin,current,read,signal,table);
        if(["company","product","frequency"].some(k=>before[k]!==current[k]))recheck=true;
        preview(table.rows);
      }
      add(table,label);
    }catch{signal.throwIfAborted();add({rows:[],warnings:["인식 실패"]},label);}
    finally{page?.cleanup();}
  }
  return notes;
}
export async function importFiles(files,serial,signal,progress,preview=()=>{}) {
  const rows=[],warnings=[],notes=[];
  let shared,session;
  const read=(c,mode)=>shared.tableTsv(c,signal,session,mode);
  const add=(result,label)=>{
    rows.push(...result.rows);
    for(const warn of result.warnings)warnings.push(label+" · "+warn);
  };
  try{
    for(const [i,file] of files.entries()){
      signal.throwIfAborted();
      const source={file:file.name,fileId:serial+i},meta={};
      const report=(p,total,stage)=>progress(i+1,p,total,stage);
      report(1,1,"자료 열기");
      let pdf=null;
      try{
        if(file.size>64*1024*1024){warnings.push(file.name+" · 64MB 이하로 나누어 주세요.");continue;}
        if(/\.xlsx$/i.test(file.name)){
          const table=await workbook(file,source,await library("JSZip"));
          add(table,file.name);preview(table.rows);continue;
        }
        shared??=await sharedDocuments();
        session??=shared.ocrSession();
        if(!/\.webp$/i.test(file.name))pdf=await shared.openFile(file);
        if(!pdf){
          report(1,1,"이미지 인식");
          const table=await imagePage(file,{...source,page:1},meta,read);
          add(table,file.name);preview(table.rows);continue;
        }
        const skipped=await proposal(pdf,source,signal,read,report,add,preview);
        if(skipped.length)notes.push({file:file.name,pages:skipped});
      }catch{signal.throwIfAborted();warnings.push(file.name+" · 파일 형식이나 암호 설정을 확인해 주세요.");}
      finally{await pdf?.destroy();}
    }
    signal.throwIfAborted();
    return {rows,warnings,notes};
  }finally{shared?.closeOcr(session);}
}
