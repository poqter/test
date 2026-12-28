import { isItemized } from "./receipt_pair.mjs";
import { fields } from "./rules.mjs";
import { tryStandardReceipt } from "./standard_receipt.mjs";
import {
  mixedTextReceipt, mixedReceiptCandidate, confirmMixedReceipt, readCompactScanReceipt,
  mixedCrop, mixedReceiptTitleRect, mixedScanHeading, mixedScanHeadingBands, mixedScanHeadingRect, nativeReceiptVisit,
} from "./mixed_receipt.mjs";
import { tryRotatedReceipt, rotatedAncillaryKind } from "./rotated_receipt.mjs";
import { receiptGrid, receiptCrops, totalValues } from "./scan.mjs";
const pdfBase = new URL("../modules.resources.image_to_pdf.hwarang_pdf_tools/vendor/", import.meta.url);
const vendor = new URL("./vendor/", import.meta.url);
let renderer, library;
const MAX_EDGE = 2850;
export async function openFile(file) {
  const signature = new Uint8Array(await file.slice(0, 8).arrayBuffer());
  if (new TextDecoder().decode(signature.slice(0, 5)) === "%PDF-") {
    renderer ??= import(new URL("pdf.min.mjs", pdfBase));
    const pdf = await renderer;
    pdf.GlobalWorkerOptions.workerSrc = new URL("pdf.worker.min.mjs", pdfBase).href;
    const task = pdf.getDocument({data: new Uint8Array(await file.arrayBuffer()), isEvalSupported: false,
      cMapUrl: new URL("cmaps/", pdfBase).href, cMapPacked: true,
      standardFontDataUrl: new URL("standard_fonts/", pdfBase).href});
    try {return await task.promise;} catch (e) {await task.destroy(); throw e;}
  }
  if ((signature[0] === 137 && signature[1] === 80 && signature[2] === 78 && signature[3] === 71) ||
      (signature[0] === 255 && signature[1] === 216 && signature[2] === 255)) return null;
  throw new Error("unsupported");
}
function lines(items) {
  const rows = [];
  for (const item of items.filter(x => typeof x.str === "string" && x.str.trim())) {
    const x = item.transform[4], y = item.transform[5];
    const tolerance = Math.min(3, Math.max(1, item.height * .23));
    let row = rows.find(r => Math.abs(r.y - y) <= tolerance);
    if (!row) {row = {y, cols: []}; rows.push(row);}
    row.cols.push({x, w:item.width, s:item.str, h:item.height});
  }
  return rows.sort((a,b)=>b.y-a.y).map(row => {
    let text = "", end = -Infinity;
    for (const cell of row.cols.sort((a,b)=>a.x-b.x)) {
      if (text) text += cell.x - end > Math.max(4,cell.h * .65) ? "  " : " ";
      text += cell.s; end = cell.x + cell.w;
    }
    return text;
  }).join("\n");
}
function startLibrary() {
  if (!library) library = new Promise((resolve,reject) => {
    const script = document.createElement("script");
    script.src = new URL("tesseract.min.js",vendor).href;
    script.onload = () => resolve(window.Tesseract);
    script.onerror = () => {library = null; reject(new Error("OCR assets"));};
    document.head.append(script);
  });
  return library;
}
export function ocrSession() {
  return {worker:null,version:0};
}
export function closeOcr(session) {
  if(!session)return;
  session.version++;
  if(session.worker){void session.worker.terminate();session.worker=null;}
}
// Table readers use their own session. No receipt heuristics or network calls.
export function tableTsv(canvas, signal, session, mode="sparse") {
  return recognize(canvas, signal, session, {table:mode});
}
async function recognize(canvas, signal, existing=null, {mixed=null, bulk=false, compactCanvas=null, itemizedMode="", table=""}={}) {
  const lib = await startLibrary();
  signal.throwIfAborted();
  const session=existing??ocrSession();
  const version=session.version;
  let timeout, onAbort;
  const getWorker=async()=>{
    if(session.worker)return session.worker;
    const w=await lib.createWorker(["kor","eng"],1,{
      workerPath:new URL("worker.min.js",vendor).href,
      corePath:new URL("tesseract-core-lstm.js",vendor).href,
      langPath:vendor.href.replace(/\/$/,""),
      workerBlobURL:false,cacheMethod:"none",gzip:true,errorHandler:()=>{},
    });
    if(signal.aborted||version!==session.version){void w.terminate();throw new Error("cancelled");}
    return (session.worker=w);
  };
  try {
    return await Promise.race([
      getWorker().then(async w=>{
        const readCrop=async(target,mode,tsv)=>{
          signal.throwIfAborted();
          await w.setParameters({
            tessedit_pageseg_mode:mode==="line"?lib.PSM.SINGLE_LINE:mode==="block"?lib.PSM.SINGLE_BLOCK:lib.PSM.SPARSE_TEXT,
            tessedit_char_whitelist:"",preserve_interword_spaces:"1",
          });
          const {data}=await w.recognize(target,{},tsv?{tsv:true}:undefined);
          return tsv?(data.tsv??""):(data.text??"");
        };
        if(table)return readCrop(canvas,table,true);
        async function cropText(rect,mode){
          const target=mixedCrop(canvas,rect);
          try{return await readCrop(target,mode,false);}
          finally{target.width=target.height=0;}
        }
        if(itemizedMode==="read")return {text:await readCrop(canvas,"sparse"),documentKind:"itemized"};
        if(mixed) {
          const title=await cropText(mixedReceiptTitleRect,"line");
          return confirmMixedReceipt(mixed,title).text??"";
        }
        const standard=await tryStandardReceipt(canvas,w,lib);
        if(standard)return standard;
        signal.throwIfAborted();
        const rotated=await tryRotatedReceipt(canvas,w,lib);
        if(rotated)return rotated;
        if(bulk){
          const alternate=compactCanvas?await compactCanvas():null;
          let compact;
          try{compact=await readCompactScanReceipt(alternate??canvas,readCrop);}
          finally{if(alternate)alternate.width=alternate.height=0;}
          if(compact.kind==="receipt")return compact.text+(
            compact.visit==="outpatient"?"\n진료 구분: 통원":compact.visit==="inpatient"?"\n진료 구분: 입원":"");
          const head=await cropText(mixedScanHeadingRect,"sparse");
          let heading=mixedScanHeading(head);
          if(heading.kind!=="nonreceipt"){
            for(const rect of mixedScanHeadingBands){
              heading=mixedScanHeading(await cropText(rect,"line"));
              if(heading.kind==="nonreceipt")break;
            }
          }
          if(heading.kind==="nonreceipt")return {text:"",documentKind:"nonreceipt"};
          const rotatedKind=await rotatedAncillaryKind(canvas,w,lib,signal);
          if(rotatedKind==="itemized")return itemizedMode==="defer"
            ? {text:"",documentKind:"itemized",needsItemizedRead:true}
            : {text:await readCrop(canvas,"sparse"),documentKind:"itemized"};
          if(rotatedKind==="certificate"||rotatedKind==="prescription")return {text:"",documentKind:"nonreceipt"};
        }
        const grid=bulk?null:receiptGrid(canvas);
        if(grid){
          const [left,right]=receiptCrops(canvas,grid);
          try{
            await w.setParameters({tessedit_pageseg_mode:lib.PSM.SPARSE_TEXT,preserve_interword_spaces:"1"});
            const a=(await w.recognize(left,{}, {tsv:true})).data;
            const b=(await w.recognize(right,{}, {tsv:true})).data;
            const values=totalValues(a.tsv,b.tsv,grid.candidates.length);
            if(values)return [
              "급여 본인부담금 "+values[0], "공단부담금 "+values[1],
              "급여 전액본인부담금 "+values[2], "비급여 "+values[3],
            ].join("\n");
          }finally{left.width=left.height=right.width=right.height=0;}
        }
        await w.setParameters({tessedit_pageseg_mode:lib.PSM.SINGLE_BLOCK,preserve_interword_spaces:"1",tessedit_char_whitelist:""});
        if(bulk && canvas.height>1150) {
          const smaller=document.createElement("canvas");
          smaller.height=1150;smaller.width=Math.round(canvas.width*1150/canvas.height);
          smaller.getContext("2d").drawImage(canvas,0,0,smaller.width,smaller.height);
          try {
            const {data}=await w.recognize(smaller);
            return data.confidence>=45?data.text:"";
          }finally{smaller.width=smaller.height=0;}
        }
        const {data}=await w.recognize(canvas);
        return data.confidence>=45?data.text:"";
      }),
      new Promise((_,reject)=>{
        onAbort=()=>reject(new Error("cancelled"));
        signal.addEventListener("abort",onAbort,{once:true});
        timeout=setTimeout(()=>reject(new Error("OCR timeout")),bulk?42000:45000);
      }),
    ]);
  }catch(error){
    closeOcr(session);
    throw error;
  }finally{
    clearTimeout(timeout);
    signal.removeEventListener("abort",onAbort);
    if(!existing)closeOcr(session);
  }
}
export async function readDocument(file, pdf, number, rotation, signal, status, fingerprint = null, ocr = null, itemizedMode = "") {
  signal.throwIfAborted();
  const canvas = document.createElement("canvas");
  let bitmap, render, onAbort;
  try {
    if (pdf) {
      const page = await pdf.getPage(number);
      const items=(await page.getTextContent()).items;
      const native = lines(items);
      const profile=fingerprint?mixedTextReceipt(native):null;
      if(itemizedMode!=="read"&&fingerprint&&isItemized(native))return {text:native,scanned:false,documentKind:"itemized"};
      if(profile?.kind==="nonreceipt")return {text:"",scanned:false,documentKind:"nonreceipt"};
      const mixed=fingerprint?mixedReceiptCandidate(items,page.view):null;
      const kind=mixed?nativeReceiptVisit(native):null;
      const visit=kind==="outpatient"?"통원":kind==="inpatient"?"입원":"";
      // The native template independently verifies three printed totals and
      // aligned rows. A native actual visit value (not a list of choices)
      // identifies this as a completed receipt even when its title is artwork.
      const nativeHeader=Boolean(mixed&&visit);
      const hasNative=!mixed&&native.replace(/\s/g,"").length >= 24 && /[가-힣]/.test(native);
      if(hasNative&&!fingerprint)return {text:native,scanned:false};
      if(!hasNative)status("스캔 문서를 기기에서 읽는 중…");
      const angle = (page.rotate + rotation) % 360;
      const raw = page.getViewport({scale:1,rotation:angle});
      const viewport = page.getViewport({scale:Math.min(3, (hasNative ? 780 : fingerprint&&Math.min(raw.width,raw.height)<1400 ? 1700 : MAX_EDGE) / Math.max(raw.width,raw.height)),rotation:angle});
      canvas.width = Math.ceil(viewport.width); canvas.height = Math.ceil(viewport.height);
      signal.throwIfAborted();
      render = page.render({canvasContext:canvas.getContext("2d"),viewport});
      onAbort = () => render.cancel();
      signal.addEventListener("abort",onAbort,{once:true});
      await render.promise;
      const digest=itemizedMode!=="read"&&fingerprint?await fingerprint(canvas):null;
      if(itemizedMode==="read"){
        const result=await recognize(canvas,signal,ocr,{itemizedMode});
        return {...result,scanned:true};
      }
      if(hasNative){
        // A missing PDF font can leave two different text pages with identical pixels.
        const textHash=digest&&await crypto.subtle.digest("SHA-256",new TextEncoder().encode(native));
        const nativeDigest=textHash&&Array.from(new Uint8Array(textHash),n=>n.toString(16).padStart(2,"0")).join("");
        return {text:native,scanned:false,digest:digest&&digest+":"+nativeDigest};
      }
      // The compact ruled form's thin digits are more stable at a second
      // raster resolution. Render only on fallback, never re-upload the PDF.
      const compactCanvas=Math.min(raw.width,raw.height)<1400&&raw.width/raw.height>=.67&&raw.width/raw.height<=.75?async()=>{
        const compact=document.createElement("canvas");
        const vp=page.getViewport({scale:Math.min(1.9,MAX_EDGE/Math.max(raw.width,raw.height)),rotation:angle});
        compact.width=Math.ceil(vp.width);compact.height=Math.ceil(vp.height);
        signal.throwIfAborted();
        render=page.render({canvasContext:compact.getContext("2d"),viewport:vp});
        try{await render.promise;return compact;}
        catch(error){compact.width=compact.height=0;throw error;}
      }:null;
      const recognized=nativeHeader?["진료비 계산서 영수증", ...Object.values(fields).map((label,i)=>label+" "+mixed[i])].join("\n")
        :await recognize(canvas,signal,ocr,{mixed,bulk:Boolean(fingerprint),compactCanvas,itemizedMode});
      const value=typeof recognized==="string"?{text:recognized}:recognized;
      // On this reconciled native template the PDF emits the actual checked
      // visit value, not all choices. Never infer a visit type from a title
      // listing both outpatient and inpatient choices on a scanned receipt.
      if(mixed&&value.text){
        if(visit)value.text+="\n진료 구분: "+visit;
      }
      return {...value,scanned:!mixed,digest};
    } else {
      status("사진을 기기에서 읽는 중…");
      bitmap = await createImageBitmap(file);
      if (bitmap.width * bitmap.height > 40000000) throw new Error("too large");
      const scale = Math.min(1,MAX_EDGE/Math.max(bitmap.width,bitmap.height));
      const swap = rotation % 180 !== 0;
      canvas.width=Math.ceil((swap?bitmap.height:bitmap.width)*scale);
      canvas.height=Math.ceil((swap?bitmap.width:bitmap.height)*scale);
      const ctx=canvas.getContext("2d");
      ctx.fillStyle="#fff"; ctx.fillRect(0,0,canvas.width,canvas.height);
      ctx.translate(canvas.width/2,canvas.height/2);ctx.rotate(rotation*Math.PI/180);
      ctx.drawImage(bitmap,-bitmap.width*scale/2,-bitmap.height*scale/2,bitmap.width*scale,bitmap.height*scale);
    }
    const found=await recognize(canvas,signal,ocr,{bulk:Boolean(fingerprint),itemizedMode});
    return {...(typeof found==="string"?{text:found}:found),scanned:true,digest:itemizedMode!=="read"&&fingerprint?await fingerprint(canvas):null};
  } finally {
    if (onAbort) signal.removeEventListener("abort",onAbort);
    bitmap?.close();
    canvas.width=canvas.height=0;
  }
}
