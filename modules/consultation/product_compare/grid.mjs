// Locate ruled tables from the document itself, independently of viewer zoom and margins.
import {makeRow} from "./input.mjs";
import {norm,FAIL,EMPTY,money} from "./model.mjs";
export function words(tsv) {
  const out=[];
  for(const line of tsv.split("\n")){
    const f=line.split("\t");
    if(f[0]!=="5"||!f[11]?.trim())continue;
    out.push({x:+f[6],y:+f[7],w:+f[8],h:+f[9],s:f[11].trim(),conf:+f[10]});
  }
  return out;
}
export function canvas(w,h){
  const c=document.createElement("canvas");
  c.width=Math.ceil(w);c.height=Math.ceil(h);return c;
}
export function locate(c) {
  const {width:w,height:h}=c;
  const rgba=c.getContext("2d",{willReadFrequently:true}).getImageData(0,0,w,h).data;
  const dark=new Uint8Array(w*h);
  for(let i=0;i<w*h;i++)dark[i]=rgba[4*i+1]<224&&rgba[4*i+3]>140;
  const sets=[];
  for(let y=0;y<h;y++){
    let x=0;
    while(x<w){
      while(x<w&&!dark[y*w+x])x++;
      const x0=x;
      while(x<w&&dark[y*w+x])x++;
      const size=x-x0;
      if(size<Math.max(120,w*.21))continue;
      let set=sets.find(g=>Math.abs(g.l-x0)+Math.abs(g.r-x)<size*.025);
      if(!set){set={l:x0,r:x,ys:[]};sets.push(set);}
      const prev=set.ys.at(-1);
      if(prev&&y-prev.b<=2)prev.b=y;
      else set.ys.push({t:y,b:y});
    }
  }
  const blocks=[];
  for(const {l,r,ys} of sets){
    if(ys.length<3)continue;
    const width=r-l,edges=[];
    for(let i=1;i<ys.length;i++){
      const y0=ys[i-1].b+1,y1=ys[i].t,hh=y1-y0;
      if(hh<7||hh>.19*width)continue;
      const cuts=[l];
      for(let x=l+3;x<r-3;x++){
        let n=0;
        for(let y=y0;y<y1;y++)n+=dark[y*w+x];
        if(n<hh*.92||x-cuts.at(-1)<width*.012)continue;
        cuts.push(x);
      }
      cuts.push(r);
      if(cuts.length<4||cuts.length>15)continue;
      edges.push({y0,y1,cuts});
    }
    for(const e of edges){
      const b=blocks.find(b=>b.cuts.length===e.cuts.length&&e.cuts.every((x,j)=>Math.abs(x-b.cuts[j])<width*.009)
        &&e.y0-b.rows.at(-1).y1<width*.025);
      if(b)b.rows.push(e);else blocks.push({rows:[e],cuts:e.cuts});
    }
  }
  return blocks.filter(b=>b.rows.length>=3).sort((a,b)=>b.rows.length-a.rows.length);
}
// These are relative column proportions, checked against *all* detected separators.
// A new layout falls back to header detection instead of mapping arbitrary columns.
export function layout(b) {
  const f=b.cuts.map(x=>(x-b.cuts[0])/(b.cuts.at(-1)-b.cuts[0]));
  const is=a=>a.length+2===f.length&&a.every((n,i)=>Math.abs(n-f[i+1])<.023);
  if(is([.04,.10,.16,.657,.815,.92]))return {type:"list",keys:["kind","group","code","name","both","amount","premium"]};
  if(is([.53,.645,.784,.872]))return {type:"terms",keys:["name","amount","term","pay","premium"]};
  if(is([.069,.417,.567,.713,.87]))return {type:"initial",keys:["kind","name","amount","term","pay","premium"]};
  return null;
}
export async function readColumn(c,b,index,read,mode="block",filter=null,dense=false){
  const x=b.cuts[index]+2,w=b.cuts[index+1]-x-1;
  const minHeight=Math.min(...b.rows.map(r=>r.y1-r.y0));
  const factor=dense?Math.min(2.7,1800/w):Math.min(4,Math.max(1,72/minHeight),1800/w);
  const centers=[];
  let pos=0;
  for(const row of b.rows){
    const h=Math.round((row.y1-row.y0)*factor);
    const gap=dense?14:12;
    centers.push({start:pos+gap,end:pos+gap+h});pos+=h+2*gap;
  }
  const out=canvas(dense?Math.round((w+3)*factor)+60:w*factor+40,pos),ctx=out.getContext("2d");
  ctx.fillStyle="white";ctx.fillRect(0,0,out.width,out.height);
  ctx.imageSmoothingQuality="high";
  for(let i=0;i<b.rows.length;i++){
    const {y0,y1}=b.rows[i],{start,end}=centers[i];
    if(dense)ctx.drawImage(c,x,y0,w-1,y1-y0,30,start,(w-1)*factor,(y1-y0)*factor);
    else ctx.drawImage(c,x,y0,w,y1-y0,20,start,out.width-40,end-start);
  }
  if(dense){
    const pixels=ctx.getImageData(0,0,out.width,out.height);
    for(let j=0;j<pixels.data.length;j+=4){
      pixels.data[j]=pixels.data[j+1]=pixels.data[j+2]=(pixels.data[j]-207)*1.6+255;
    }
    ctx.putImageData(pixels,0,0);
  }
  try{
    const adjusted=filter?filter(out):out;
    const tokens=words(await read(adjusted,mode));
    if(adjusted!==out)adjusted.width=adjusted.height=0;
    return centers.map(({start,end})=>tokens.filter(t=>t.y+t.h/2>=start&&t.y+t.h/2<end).map(t=>t.s).join(""));
  }finally{out.width=out.height=0;}
}
function contrast(c,b,width,white) {
  const dy=Math.min(...b.rows.map(r=>r.y1-r.y0));
  const k=width/(72/dy);
  const dest=canvas(Math.min(2100,c.width*k),c.height);
  const ctx=dest.getContext("2d",{willReadFrequently:true});
  ctx.drawImage(c,0,0,dest.width,dest.height);
  if(!white)return dest;
  const p=ctx.getImageData(0,0,dest.width,dest.height);
  for(let i=0;i<p.data.length;i+=4){
    const v=(p.data[i]-white)*1.65+255;
    p.data[i]=p.data[i+1]=p.data[i+2]=v;
  }
  ctx.putImageData(p,0,0);return dest;
}
async function retryColumn(c,b,i,read,width,white){
  // Remove the pale stamp before enlargement rather than amplifying its edges.
  const tmp=canvas(c.width,c.height);
  const ctx=tmp.getContext("2d");
  const p=c.getContext("2d").getImageData(0,0,c.width,c.height);
  for(let j=0;j<p.data.length;j+=4){
    const v=(p.data[j]-white)*1.65+255;
    p.data[j]=p.data[j+1]=p.data[j+2]=v;
  }
  ctx.putImageData(p,0,0);
  try{return await readColumn(tmp,b,i,read,"block",x=>contrast(x,b,width,0));}
  finally{tmp.width=tmp.height=0;}
}
export async function readGrid(c,b,config,read,source,meta) {
  const {keys,type}=config;
  const cols={};
  for(const [i,k] of keys.entries()){
    if(["kind","group"].includes(k))continue;
    // Small multiline names need balanced spacing. Preserve mixed Latin text in broad columns.
    const compact=k==="name"&&type==="list";
    const dense=compact&&b.rows.filter(r=>(r.y1-r.y0)>(b.cuts.at(-1)-b.cuts[0])*.043).length>b.rows.length/3;
    const filter=compact&&!dense?x=>contrast(x,b,3.2,186):null;
    cols[k]=await readColumn(c,b,i,read,"block",filter,dense);
    if(k==="premium"&&type!=="list"){
      const retry=await retryColumn(c,b,i,read,2.1,170);
      cols[k]=cols[k].map((v,i)=>{
        const alt=retry[i].replace(/^(\d{1,3})\.(\d{3})(원?)$/,"$1,$2$3");
        if(type==="initial")return alt.endsWith("원")?alt:v.endsWith("원")?v:v?FAIL:"";
        if(!Number.isInteger(money(v)))return alt;
        return Number.isInteger(money(alt))&&money(v)!==money(alt)?FAIL:v;
      });
    }
    if(k==="amount"&&type==="terms"&&cols[k].some(v=>/^\|?\d{1,3}\.\d{3}$/.test(v))){
      const retry=await retryColumn(c,b,i,read,3.2,185);
      cols[k]=cols[k].map((v,i)=>{
        if(!/^\|?\d{1,3}\.\d{3}$/.test(v))return v;
        const alt=retry[i];
        // Confirm punctuation using an independent read or a whole 만원 column.
        const cleaned=v.replace(/^\|/,"").replace(".",",");
        if(alt===cleaned||(/^\d{1,3}\.000$/.test(alt)&&alt.replace(".",",")===cleaned&&cols[k].some(x=>/,000$/.test(x))))return cleaned;
        return FAIL;
      });
    }
  }
  const h=Object.fromEntries(keys.map((k,i)=>[k,i]));
  const labels=keys.map(k=>k==="amount"&&type==="terms"?"보험가입금액(만원)":k==="premium"?"보험료(원)":k);
  const list=[];
  for(let i=0;i<b.rows.length;i++){
    const values=keys.map(k=>cols[k]?.[i]??"");
    const term=norm(cols.term?.[i]);
    if(term.includes("갱신")){
      values[h.term]=term.match(/최대\d+세/)?.[0]||term;
      h.renew=keys.length;values.push(term.split("(")[0]);
    }
    const item=makeRow(h,labels,values,{...source,row:i+1,ocr:true},meta);
    // A ruled continuation page may not repeat the payment cycle.
    // Keep the read amount, but do not treat an initial or annual premium as monthly.
    const row=b.rows[i],w=b.cuts.at(-1)-b.cuts[0],height=row.y1-row.y0;
    const snippet=canvas(w,height);
    snippet.getContext("2d").drawImage(c,b.cuts[0],row.y0,w,height,0,0,w,height);
    item.snippet=await new Promise(resolve=>snippet.toBlob(resolve,"image/png"));
    snippet.width=snippet.height=0;
    if(type==="initial"&&!cols.amount[i]&&!cols.premium[i]&&item.name.includes("서비스"))item.amount=item.premium=EMPTY;

    list.push(item);
  }
  return list;
}
