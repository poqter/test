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
async function recognize(canvas, signal, existing=null) {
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
        const grid=receiptGrid(canvas);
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
        await w.setParameters({tessedit_pageseg_mode:lib.PSM.SINGLE_BLOCK,preserve_interword_spaces:"1"});
        const {data}=await w.recognize(canvas);
        return data.confidence>=45?data.text:"";
      }),
      new Promise((_,reject)=>{
        onAbort=()=>reject(new Error("cancelled"));
        signal.addEventListener("abort",onAbort,{once:true});
        timeout=setTimeout(()=>reject(new Error("OCR timeout")),45000);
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
export async function readDocument(file, pdf, number, rotation, signal, status, fingerprint = null, ocr = null) {
  signal.throwIfAborted();
  const canvas = document.createElement("canvas");
  let bitmap, render, onAbort;
  try {
    if (pdf) {
      const page = await pdf.getPage(number);
      const native = lines((await page.getTextContent()).items);
      const hasNative=native.replace(/\s/g,"").length >= 24 && /[가-힣]/.test(native);
      if(hasNative&&!fingerprint)return {text:native,scanned:false};
      if(!hasNative)status("스캔 문서를 기기에서 읽는 중…");
      const angle = (page.rotate + rotation) % 360;
      const raw = page.getViewport({scale:1,rotation:angle});
      const viewport = page.getViewport({scale:Math.min(1.9, (hasNative ? 780 : MAX_EDGE) / Math.max(raw.width,raw.height)),rotation:angle});
      canvas.width = Math.ceil(viewport.width); canvas.height = Math.ceil(viewport.height);
      signal.throwIfAborted();
      render = page.render({canvasContext:canvas.getContext("2d"),viewport});
      onAbort = () => render.cancel();
      signal.addEventListener("abort",onAbort,{once:true});
      await render.promise;
      const digest=fingerprint?await fingerprint(canvas):null;
      if(hasNative)return {text:native,scanned:false,digest};
      return {text:await recognize(canvas,signal,ocr),scanned:true,digest};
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
    return {text:await recognize(canvas,signal,ocr),scanned:true};
  } finally {
    if (onAbort) signal.removeEventListener("abort",onAbort);
    bitmap?.close();
    canvas.width=canvas.height=0;
  }
}
