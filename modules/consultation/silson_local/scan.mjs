import { amount } from "./rules.mjs";

function peaks(values, cutoff) {
  const out=[];
  let start=-1, highest=-1;
  for (let i=0;i<=values.length;i++) {
    if (i < values.length && values[i]>=cutoff) {
      if(start===-1) {start=i;highest=i;}
      if(values[i]>values[highest]) highest=i;
    } else if(start!==-1) {out.push(highest);start=-1;}
  }
  return out;
}

/* Geometry is only a candidate locator for the standard ruled Korean form.
   Reading a row still requires the printed label and independently read totals. */
export function receiptGrid(canvas) {
  const {width:w,height:h}=canvas;
  if (w/h>.86 || w/h<.60) return null;
  const rgba=canvas.getContext("2d").getImageData(0,0,w,h).data;
  const isDark=(x,y)=>{const i=(y*w+x)*4;return rgba[i]<165&&rgba[i+1]<165&&rgba[i+2]<165&&rgba[i+3]>160;};
  const vertical=Array(w).fill(0);
  for(let x=Math.floor(w*.18);x<w*.695;x++){
    let n=0,k=0;
    for(let y=Math.floor(h*.23);y<h*.64;y+=2){n+=isDark(x,y);k++;}
    vertical[x]=n/k;
  }
  const vp=peaks(vertical,.23);
  const layouts=[];
  const ranges=[[.20,.267],[.30,.37],[.40,.47],[.50,.57],[.60,.678]];
  for(const [lo,hi] of ranges){
    const candidates=vp.filter(x=>x>=lo*w&&x<=hi*w).sort((a,b)=>vertical[b]-vertical[a]);
    if(!candidates.length)return null;
    layouts.push(candidates[0]);
  }
  if(layouts.slice(1).some((x,i)=>x-layouts[i]<w*.080||x-layouts[i]>w*.125))return null;
  const horizontal=Array(h).fill(0);
  for(let y=Math.floor(.60*h);y<.758*h;y++){
    let n=0,k=0;
    for(let x=Math.floor(w*.065);x<layouts[4];x+=2){n+=isDark(x,y);k++;}
    horizontal[y]=n/k;
  }
  const hp=peaks(horizontal,.64);
  const candidates=[];
  for(let i=1;i<hp.length;i++){
    const y0=hp[i-1], y1=hp[i], d=y1-y0;
    if(d>h*.012&&d<h*.025&&y0>=h*.636&&y0<=h*.71)candidates.push([y0,y1]);
  }
  if(!candidates.length||candidates.length>10)return null;
  return {cols:layouts,candidates};
}
const words=tsv=>(tsv??"").split("\n").slice(1).map(l=>l.split("\t")).filter(a=>a[0]==="5"&&a[11])
  .map(a=>({x:+a[6]+(+a[8])/2,y:+a[7]+(+a[9])/2,conf:+a[10],text:a.slice(11).join(" ").trim()}));

export function totalValues(tsv, rightTsv, count) {
  const rows=Array.from({length:count},()=>Array.from({length:5},()=>[]));
  for(const item of words(tsv)){
    const row=Math.floor(item.y/56), col=Math.floor(item.x/156);
    if(rows[row]?.[col])rows[row][col].push(item);
  }
  const found=rows.filter(row=>row[0].map(x=>x.text).join("").replace(/[^가-힣]/g,"")==="합계");
  if(found.length!==1)return null;
  const parts=found[0].slice(1).map(cell=>{
    if(!cell.length)return null;
    if(cell.some(t=>t.conf<55))return NaN;
    return amount(cell.map(x=>x.text).join("") )??NaN;
  });
  if(parts.some(Number.isNaN)||parts.filter(x=>x===null).length>1||parts[0]===null||parts[1]===null)return null;
  const right=words(rightTsv);
  const labels=right.filter(x=>x.x<235&&x.y<120&&x.conf>=60&&x.text.includes("진료비"));
  if(labels.length!==1)return null;
  const y=labels[0].y;
  const a=right.filter(x=>x.x>265&&x.y>=y-8&&x.y<=y+22&&x.conf>=60).map(x=>amount(x.text)).filter(x=>x!==null);
  if(a.length!==1)return null;
  const gross=a[0];
  const sum=parts.reduce((s,x)=>s+(x??0),0);
  if(gross!==sum)return null;
  // Only treat an empty printed cell as zero when the independent gross total reconciles.
  return parts.map(x=>x??0);
}
export function receiptCrops(canvas, grid) {
  const left=document.createElement("canvas"), right=document.createElement("canvas");
  left.width=780;left.height=56*grid.candidates.length;
  right.width=410;right.height=170;
  const x=left.getContext("2d"),r=right.getContext("2d");
  x.fillStyle=r.fillStyle="#fff";x.fillRect(0,0,left.width,left.height);r.fillRect(0,0,right.width,right.height);
  const w=canvas.width,h=canvas.height;
  grid.candidates.forEach(([y0,y1],i)=>{
    const rowH=y1-y0-6;
    const columns=[[w*.125,w*.215],...grid.cols.slice(0,4).map((start,k)=>[start+w*.02,grid.cols[k+1]-4])];
    columns.forEach(([x0,x1],j)=>{
      x.drawImage(canvas,x0,y0+3,x1-x0,rowH,j*156+7,i*56+7,142,42);
    });
  });
  r.drawImage(canvas,w*.668,h*.134,w*.284,h*.125,0,0,410,170);
  return [left,right];
}
