import { amount } from "./rules.mjs";

// A wide, ruled clinic receipt with a left subtotal grid and an independent
// right-hand gross total. Coordinates only locate candidates; printed Korean
// labels, parsed totals and reconciliation must all agree before returning data.
const BW=2600, BH=1838;
const TABLE=[ [48,366],[414,555],[603,744],[790,931],[980,1119] ];
const PATCHES=[
  ...TABLE.map((_,i)=>[i===0?10:i*240+205,30,i===0?395:175,42]),
  [10,141,200,48],[267,137,136,65],[10,237,1150,82],
];
const blankThreshold=.022;
const numberBounds=[[421,548],[612,741],[803,927],[994,1116]];

function sample(canvas) {
  const {width:w,height:h}=canvas;
  const rgba=canvas.getContext("2d",{willReadFrequently:true}).getImageData(0,0,w,h).data;
  const sx=w/BW,sy=h/BH;
  function dark(x,y,t=185) {
    const i=(Math.floor(y*sy)*w+Math.floor(x*sx))*4;
    return rgba[i+3]>160&&(rgba[i]*.2126+rgba[i+1]*.7152+rgba[i+2]*.0722)<t;
  }
  function line(x,X,y,Y,coverage=.54) {
    let best=0,row=null;
    for(let yy=y;yy<=Y;yy++){
      let n=0,all=0;
      for(let xx=x;xx<X;xx+=2){n+=dark(xx,yy);all++;}
      if(n/all>best){best=n/all;row=yy;}
    }
    return best>=coverage?row:null;
  }
  function ink(x,y,X,Y){
    let n=0,all=0;
    for(let yy=y;yy<Y;yy+=2)for(let xx=x;xx<X;xx+=2){n+=dark(xx,yy);all++;}
    return n/all;
  }
  const rects=[], empty=[];
  for(const [x,X] of TABLE) {
    const a=line(Math.max(x,248),X,1548,1567);
    const b=line(Math.max(x,248),X,1590,1609,x===TABLE[0][0]?.42:.54);
    if(a===null||b===null||b-a<35||b-a>47)return null;
    rects.push([x,a+4,X,b-4]);empty.push(ink(x,a+4,X,b-4)<blankThreshold);
  }
  // The label and amount are separate readings from the right summary.
  const l=line(1180,1338,337,355), r=line(1435,1554,337,355);
  if(l===null||r===null||Math.abs(l-r)>13)return null;
  return {sx,sy,empty,rects:[...rects,
    [1180,l+4,1339,l+39],[1452,r+8,1563,r+52],[385,61,1398,125],
  ]};
}
function rotate(canvas,degrees) {
  const c=document.createElement("canvas");
  const quarter=degrees%180!==0;
  c.width=quarter?canvas.height:canvas.width;
  c.height=quarter?canvas.width:canvas.height;
  const ctx=c.getContext("2d",{willReadFrequently:true});
  ctx.fillStyle="#fff";ctx.fillRect(0,0,c.width,c.height);
  ctx.translate(c.width/2,c.height/2);ctx.rotate(degrees*Math.PI/180);
  ctx.drawImage(canvas,-canvas.width/2,-canvas.height/2);
  return c;
}
function composite(canvas,grid,mode) {
  const c=document.createElement("canvas");
  c.width=1400;c.height=340;
  const ctx=c.getContext("2d",{willReadFrequently:true});
  ctx.fillStyle="#fff";ctx.fillRect(0,0,c.width,c.height);
  grid.rects.forEach(([x,y,X,Y],i)=>{
    const [outX,outY,w,h]=PATCHES[i];
    const crop=(x0,y0,x1,y1,u,v,p,q)=>ctx.drawImage(canvas,x0*grid.sx,y0*grid.sy,(x1-x0)*grid.sx,(y1-y0)*grid.sy,u,v,p,q);
    if(i===0){
      // Bring the two distant printed characters of the total label together.
      crop(54,y,96,Y,outX+8,outY,54,h);
      crop(319,y,361,Y,outX+58,outY,54,h);
    }else if(mode===2&&i===6)crop(x-2,y,X-4,Y+5,outX,outY,w,h);
    else if(mode===2&&i>=1&&i<=4)crop(x,y-1,X,Y+2,outX,outY,w,h);
    else crop(x,y,X,Y,outX,outY,w,h);
  });
  if(mode!==0){
    const im=ctx.getImageData(0,0,c.width,c.height);
    for(let i=0;i<im.data.length;i+=4){
      const t=(im.data[i]+im.data[i+1]+im.data[i+2])/3;
      im.data[i]=im.data[i+1]=im.data[i+2]=mode===2?Math.max(0,Math.min(255,(t-85)*2.1)):Math.max(0,Math.min(255,(t-50)*1.60));
    }
    ctx.putImageData(im,0,0);
  }
  return c;
}
function tokens(tsv) {
  return (tsv??"").split("\n").map(l=>l.split("\t")).filter(a=>a[0]==="5"&&a[11])
    .map(a=>({x:+a[6]+(+a[8])/2,y:+a[7]+(+a[9])/2,h:+a[9],conf:+a[10],text:a.slice(11).join(" ").trim()}));
}
function readCells(tsv) {
  const cells=Array.from({length:8},()=>[]);
  for(const word of tokens(tsv)){
    const i=PATCHES.findIndex(([x,y,w,h])=>word.x>=x-5&&word.x<=x+w+5&&word.y>=y-5&&word.y<=y+h+5);
    if(i>=0)cells[i].push(word);
  }
  return cells;
}
function headings(cells) {
  const hangul=(i,confidence)=>cells[i].filter(w=>w.conf>=confidence).sort((a,b)=>a.x-b.x)
    .map(w=>w.text).join("").replace(/[^가-힣]/g,"");
  const title=hangul(7,38);
  return [hangul(0,55)==="합계",hangul(5,55).includes("진료비총액"),
    /진료비.*(?:계산서|영수증)/.test(title)&&!/세부|산정내역|견적|예상|추정|모의|안내/.test(title)];
}
export function verifiedWideReceipt(tsv, empty, ...extraHeadings) {
  const cells=readCells(tsv);
  const matching=headings(cells), alternatives=extraHeadings.filter(Boolean).map(tsv=>headings(readCells(tsv)));
  if(matching.some((ok,i)=>!ok&&!alternatives.some(a=>a[i])))return "";
  function number(i) {
    const words=cells[i];
    if(!words.length)return null;
    if(words.some(t=>t.conf<(i===6?48:55)))return NaN;
    const raw=words.sort((a,b)=>a.x-b.x).map(w=>w.text).join("");
    // A tightly grouped period is a known OCR punctuation ambiguity. It
    // remains valid only if the amount independently reconciles below.
    const norm=/^\d{1,3}(?:\.\d{3})+$/.test(raw)?raw.replaceAll(".",","):raw;
    return amount(norm)??NaN;
  }
  const gross=number(6), parts=cells.slice(1,5).map((_,i)=>number(i+1));
  if(!Number.isSafeInteger(gross)||gross<=0||parts.some(Number.isNaN)||parts[0]===null||parts[1]===null||
    parts.some((n,i)=>n===null&&!empty[i+1])||parts.reduce((s,n)=>s+(n??0),0)!==gross)return "";
  // The title can list both visit types with checkboxes, so leave visit settings manual.
  return ["진료비 계산서 영수증","급여 본인부담금 "+parts[0],"공단부담금 "+parts[1],
    "급여 전액본인부담금 "+(parts[2]??0),"비급여 "+(parts[3]??0)].join("\n");
}
function oneNumber(raw) {
  const text=raw.trim();
  return amount(/^\d{1,3}(?:\.\d{3})+$/.test(text)?text.replaceAll(".",","):text);
}
async function recognizeSubtotal(canvas,layout,worker,lib) {
  const [,y,,Y]=layout.rects[0], panel=document.createElement("canvas");
  panel.width=172;panel.height=133;
  const ctx=panel.getContext("2d",{willReadFrequently:true});
  const top=(y+Y)/2-15;
  try{
    for(const [x,wanted] of [[54,"합"],[316,"계"]]){
      ctx.fillStyle="#fff";ctx.fillRect(0,0,172,133);
      ctx.drawImage(canvas,x*layout.sx,top*layout.sy,44*layout.sx,31*layout.sy,20,20,132,93);
      let ok=false;
      for(const mode of [lib.PSM.SINGLE_CHAR,lib.PSM.SINGLE_LINE]){
        await worker.setParameters({tessedit_pageseg_mode:mode});
        const {data}=await worker.recognize(panel);
        if(data.text.trim()===wanted&&data.confidence>=55){ok=true;break;}
      }
      if(!ok)return false;
    }
    return true;
  }finally{panel.width=panel.height=0;}
}
// Some photocopies move the printed digits upwards, across a table line.
// Suppress only long horizontal rules for an alternative reading; the
// independent printed total must still match the four numbers.
function removeRuling({data,width,height}, gross, binary) {
  const dark=(x,y)=>data[(y*width+x)*4]<160;
  const rows=new Set(), pad=20;
  for(let y=1;y<height-1;y++){
    let count=0;
    for(let x=pad;x<width-pad;x++)count+=dark(x,y);
    if(count>=(width-pad*2)*.32&&(!gross||y<height*.25))rows.add(y);
  }
  for(const y of rows){
    let above=y-1,below=y+1;
    while(rows.has(above))above--;
    while(rows.has(below))below++;
    if(above<0||below>=height)continue;
    for(let x=pad;x<width-pad;x++)for(let c=0;c<3;c++)
      data[(y*width+x)*4+c]=Math.min(data[(above*width+x)*4+c],data[(below*width+x)*4+c]);
  }
  if(binary)for(let i=0;i<data.length;i+=4){
    const v=(data[i]+data[i+1]+data[i+2])/3<135?0:255;
    data[i]=data[i+1]=data[i+2]=v;
  }
}
async function numericFallback(canvas,layout,worker,lib,reads) {
  const flags=reads.filter(Boolean).map(tsv=>headings(readCells(tsv)));
  if([1,2].some(i=>!flags.some(f=>f[i])))return "";
  if(!flags.some(f=>f[0])&&!(await recognizeSubtotal(canvas,layout,worker,lib)))return "";
  await worker.setParameters({tessedit_pageseg_mode:lib.PSM.SINGLE_LINE,tessedit_char_whitelist:"0123456789,."});
  try{
    return await readNumbers(false)||await readNumbers(true);
  }finally{await worker.setParameters({tessedit_char_whitelist:""});}
  async function readNumbers(overlapping){
    const all=[];
    for(const key of [1,2,3,4,6]){
      const isBlank=key>=3&&key<=4&&layout.empty[key];
      if(!overlapping&&isBlank){all.push([0]);continue;}
      const base=layout.rects[key],found=new Set(isBlank?[0]:[]);
      for(const variant of overlapping?[0,1,2,3]:[0,1,2]){
        const [x,y,X,Y]=base;
        let d;
        if(variant>=2&&overlapping){
          if(key===6)d=[1400,y-9,1557,y+37];
          else{
            const [left,right]=numberBounds[key-1];
            d=[left,y-22,right,y+14+(key===4?1:0)];
          }
        }else if(variant===2){
          if(key===6)d=[1448,353,1563,402];
          else{
            const [left,right]=[[422,548],[606,741],[790,925],[984,1114]][key-1], drift=Math.max(0,key-2);
            d=[left,y-1-drift,right,y+33-drift];
          }
        }else d=key===6?[x-(variant?10:4),y-1,X+(variant?7:0),Y+(variant?1:-4)]:[x+2,y-(variant?2:0),X-2,Y+(variant?1:-1)];
        await worker.setParameters({tessedit_pageseg_mode:variant===2&&(!overlapping||key!==6)?lib.PSM.RAW_LINE:lib.PSM.SINGLE_LINE});
        const box=document.createElement("canvas");
        box.width=overlapping?Math.round((d[2]-d[0])*3)+40:415;
        box.height=overlapping?Math.round((d[3]-d[1])*3)+40:118;
        const ctx=box.getContext("2d",{willReadFrequently:true});
        ctx.fillStyle="#fff";ctx.fillRect(0,0,box.width,box.height);
        ctx.drawImage(canvas,d[0]*layout.sx,d[1]*layout.sy,(d[2]-d[0])*layout.sx,(d[3]-d[1])*layout.sy,20,overlapping?20:12,box.width-40,overlapping?box.height-40:90);
        if(variant){
          const pixels=ctx.getImageData(0,0,box.width,box.height);
          if(overlapping&&variant>=2)removeRuling(pixels,key===6,variant===3);
          else for(let i=0;i<pixels.data.length;i+=4){
            const v=(pixels.data[i]+pixels.data[i+1]+pixels.data[i+2])/3;
            pixels.data[i]=pixels.data[i+1]=pixels.data[i+2]=Math.max(0,Math.min(255,(v-72)*1.82));
          }
          ctx.putImageData(pixels,0,0);
        }
        try{
          const result=(await worker.recognize(box)).data;
          const value=oneNumber(result.text);
          if(value!==null&&result.confidence>=50)found.add(value);
        }finally{box.width=box.height=0;}
      }
      if(!found.size)return "";
      all.push([...found]);
    }
    const valid=new Map();
    const [person,insurer,full,other,gross]=all;
    for(const a of person)for(const b of insurer)for(const c of full)for(const d of other){
      if(a+b+c+d<=0||!gross.includes(a+b+c+d))continue;
      valid.set([a,b,c,d].join(":"),[a,b,c,d]);
    }
    if(valid.size!==1)return "";
    const [a,b,c,d]=[...valid.values()][0];
    return ["진료비 계산서 영수증","급여 본인부담금 "+a,"공단부담금 "+b,
      "급여 전액본인부담금 "+c,"비급여 "+d].join("\n");
  }
}
export async function tryRotatedReceipt(canvas,worker,lib) {
  const aspect=canvas.width/canvas.height;
  if(!((aspect>=1.36&&aspect<=1.47)||(aspect>=.68&&aspect<=.74)))return "";
  for(const degrees of aspect<1?[-90,90]:[0,180]){
    const wide=degrees===0?canvas:rotate(canvas,degrees);
    try{
      const layout=sample(wide);
      if(!layout)continue;
      await worker.setParameters({tessedit_pageseg_mode:lib.PSM.SPARSE_TEXT,preserve_interword_spaces:"1"});
      const reads=[];
      for(const mode of [0,1,2]){
        if(mode===2)await worker.setParameters({tessedit_char_whitelist:"0123456789,."});
        const panel=composite(wide,layout,mode);
        try{
          const {data}=await worker.recognize(panel,{}, {tsv:true});
          reads.push(data.tsv);
          const supported=new Set(reads.map(tsv=>verifiedWideReceipt(tsv,layout.empty,...reads)).filter(Boolean));
          if(supported.size>1)return "";
          if(supported.size===1)return [...supported][0];
        }finally{
          panel.width=panel.height=0;
          if(mode===2)await worker.setParameters({tessedit_char_whitelist:""});
        }
      }
      const retry=await numericFallback(wide,layout,worker,lib,reads);
      if(retry)return retry;
    }finally{if(wide!==canvas)wide.width=wide.height=0;}
  }
  return "";
}

// Separate opt-in fallback for wrappers which can skip definite ancillary
// sheets. Return a marker only for explicit OCR'd headings, not merely when
// the sheet does not fit a receipt layout. Do not include original text.
export async function rotatedAncillaryKind(canvas,worker,lib,signal) {
  const ratio=Math.min(canvas.width,canvas.height)/Math.max(canvas.width,canvas.height);
  if(ratio<.62||ratio>.81)return "";
  await worker.setParameters({tessedit_pageseg_mode:lib.PSM.SPARSE_TEXT,preserve_interword_spaces:"1"});
  for(const angle of [-90,90]){
    signal?.throwIfAborted();
    const wide=rotate(canvas,angle);
    const heading=document.createElement("canvas");
    try{
      heading.width=1200;heading.height=250;
      const span=wide.width*.83;
      heading.getContext("2d").drawImage(wide,wide.width*.035,wide.height*.018,span,wide.height*.20,0,0,1200,250);
      const {data}=await worker.recognize(heading,{}, {tsv:true});
      const good=tokens(data.tsv).filter(x=>x.conf>=58&&x.h>=15);
      for(const word of good){
        const sameRow=good.filter(x=>Math.abs(x.y-word.y)<16).sort((a,b)=>a.x-b.x);
        const merged=sameRow.map(x=>x.text).join("").replace(/[^가-힣]/g,"");
        if(/진료비(?:세부산정|세부|상세)내역(?:서)?/.test(merged))return "itemized";
        if(/처방전/.test(merged)&&!/계산서|영수증/.test(merged))return "prescription";
        if(/(?:외래|통원|입원|수술|진료)확인서|진단서/.test(merged)&&
          !/계산서|영수증/.test(merged))return "certificate";
      }
      // Older itemized statements can print their centered heading lower
      // on the sheet, with wider spaces between Korean characters.
      heading.width=830;heading.height=200;
      for(const [x,y,X,Y] of [[.33,.02,.68,.14],[.38,.032,.59,.108]]){
        const ctx=heading.getContext("2d");
        ctx.fillStyle="#fff";ctx.fillRect(0,0,830,200);
        ctx.drawImage(wide,wide.width*x,wide.height*y,wide.width*(X-x),wide.height*(Y-y),15,15,800,170);
        const {data}=await worker.recognize(heading);
        const title=data.text.replace(/[^가-힣]/g,"");
        if(/진료비(?:세부산정|세부|상세)내역/.test(title)&&!/영수증|계산서/.test(title))return "itemized";
      }
      heading.width=850;heading.height=110;
      await worker.setParameters({tessedit_pageseg_mode:lib.PSM.SINGLE_LINE});
      for(const [x,y,X,Y] of [[.395,.075,.585,.111],[.375,.064,.662,.12],[.30,.057,.71,.13],[.39,.265,.621,.31],[.30,.245,.71,.33]]){
        const ctx=heading.getContext("2d");
        ctx.fillStyle="#fff";ctx.fillRect(0,0,850,110);
        ctx.drawImage(wide,wide.width*x,wide.height*y,wide.width*(X-x),wide.height*(Y-y),0,0,850,110);
        const {data}=await worker.recognize(heading);
        const title=data.text.replace(/[^가-힣]/g,"");
        if(data.confidence>=47&&/진료비(?:세부산정|세부|상세)내역(?:서)?/.test(title)&&!/영수증|계산서/.test(title))return "itemized";
        if(data.confidence>=55&&/^진료비[가-힣]{0,5}내역(?:서)?$/.test(title)&&Y+.085<1){
          // Corroborate a partially read heading with the itemized-service
          // column headers. A receipt reference alone does not count.
          ctx.fillStyle="#fff";ctx.fillRect(0,0,850,110);
          const start=Y+.025, end=Math.min(.985,Y+.145);
          ctx.drawImage(wide,wide.width*.39,wide.height*start,wide.width*.56,wide.height*(end-start),0,0,850,110);
          await worker.setParameters({tessedit_pageseg_mode:lib.PSM.SPARSE_TEXT});
          const heads=(await worker.recognize(heading)).data.text.replace(/[^가-힣]/g,"");
          if(["단가","횟수","일수","금액","급여","코드"].filter(t=>heads.includes(t)).length>=3)return "itemized";
          await worker.setParameters({tessedit_pageseg_mode:lib.PSM.SINGLE_LINE});
        }
      }
      await worker.setParameters({tessedit_pageseg_mode:lib.PSM.SPARSE_TEXT});
    }finally{
      heading.width=heading.height=wide.width=wide.height=0;
    }
  }
  return "";
}
