import { amount } from "./rules.mjs";

const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const columnBands=[[.20,.28],[.30,.38],[.40,.48],[.50,.58],[.60,.69]];
function peaks(scores,threshold) {
  const found=[];let p=-1;
  for(let i=0;i<=scores.length;i++){
    if(i<scores.length&&scores[i]>=threshold){
      if(p<0||scores[i]>scores[p])p=i;
    }else if(p>=0){found.push(p);p=-1;}
  }
  return found;
}
function dark(data,w,x,y,v=172){
  const i=4*(y*w+x);
  return data[i+3]>160&&data[i]<v&&data[i+1]<v&&data[i+2]<v;
}
function geometry(canvas) {
  const w=canvas.width,h=canvas.height;
  if(w/h<.61||w/h>.85)return null;
  const data=canvas.getContext("2d",{willReadFrequently:true}).getImageData(0,0,w,h).data;
  const v=new Float32Array(w);
  for(let x=Math.floor(w*.20);x<w*.69;x++){
    let k=0,p=0;
    for(let y=Math.floor(h*.23);y<h*.62;y+=2){p+=dark(data,w,x,y);k++;}
    v[x]=p/k;
  }
  const edges=peaks(v,.12);
  const cols=columnBands.map(([a,b])=>edges.filter(x=>x>=a*w&&x<b*w).sort((x,y)=>v[y]-v[x])[0]);
  if(cols.some(x=>x===undefined)||cols.slice(1).some((x,i)=>x-cols[i]<.075*w||x-cols[i]>.12*w))return null;
  const yStart=Math.floor(h*.61), yEnd=Math.floor(h*.752), xStart=Math.floor(w*.075),xEnd=Math.floor(w*.64);
  let best=null;
  for(let i=-10;i<=10;i++){
    const slope=i*.0025, r=new Float32Array(yEnd-yStart);
    for(let y=yStart;y<yEnd;y++){
      let hits=0, count=0;
      for(let x=xStart;x<xEnd;x+=3){hits+=dark(data,w,x,y+Math.round(slope*(x-w*.35)));count++;}
      r[y-yStart]=hits/count;
    }
    const p=peaks(r,.53);
    const score=p.reduce((s,y)=>s+r[y]-.5,0);
    if(!best||score>best.score)best={score,slope,rows:p.map(y=>y+yStart)};
  }
  if(best.score<.85||best.rows.length<5)return null;
  return {cols,...best};
}
function crop(src,l,t,r,b,w,h){
  const c=document.createElement("canvas");c.width=w;c.height=h;
  const ctx=c.getContext("2d",{willReadFrequently:true});
  ctx.fillStyle="#fff";ctx.fillRect(0,0,w,h);
  ctx.drawImage(src,l,t,r-l,b-t,0,0,w,h);
  return c;
}
function parseTsv(tsv) {
  return (tsv??"").split("\n").slice(1).map(l=>l.split("\t"))
    .filter(a=>a[0]==="5"&&a[11]).map(a=>({
      x:+a[6]+(+a[8])/2,y:+a[7]+(+a[9])/2,confidence:+a[10],word:a.slice(11).join(" ").trim(),
    }));
}
async function wordBoxes(worker,image) {
  return parseTsv((await worker.recognize(image,{}, {tsv:true})).data.tsv);
}
const inkRatio=canvas=>{
  const {width,height}=canvas,p=canvas.getContext("2d").getImageData(0,0,width,height).data;
  let ink=0;for(let i=0;i<p.length;i+=4)if(p[i]<120&&p[i+1]<120&&p[i+2]<120)ink++;
  return ink/(width*height);
};
function setWhite(canvas){canvas.width=canvas.height=0;}
function locatedRow(geo, anchor, width, height){
  const mid=(.615+.125*anchor.y/440)*height-geo.slope*(.17*width-.35*width);
  const top=geo.rows.filter(y=>y<mid).at(-1);
  const bottom=geo.rows.find(y=>y>mid);
  if(top===undefined||bottom===undefined||bottom-top<height*.011||bottom-top>height*.026)return null;
  return {top,bottom};
}
export async function tryStandardReceipt(canvas, worker, lib){
  const geo=geometry(canvas);if(!geo)return "";
  const w=canvas.width,h=canvas.height,tiles=[];
  try {
    await worker.setParameters({tessedit_pageseg_mode:lib.PSM.SINGLE_LINE,tessedit_char_whitelist:""});
    let proven=false;
    for(const [x,y,X,Y,W,H] of [[.515,.064,.77,.096,360,64],[.50,.058,.76,.104,665,110],[.48,.05,.81,.12,660,145]]){
      const title=crop(canvas,w*x,h*y,w*X,h*Y,W,H);tiles.push(title);
      const header=(await worker.recognize(title)).data.text.normalize("NFKC").replace(/[ᆞㆍ]/g,"").replace(/[^가-힣]/g,"");
      if(/견적|예상|추정|모의|가계산|세부/.test(header))return "";
      if(/진료비.{0,2}(?:계산서.{0,2})?영수[증중]/.test(header)){proven=true;break;}
    }
    if(!proven){
      // Support titles whose leading characters are too faint, but still
      // require both printed title words and a separate medical-total label.
      for(const [x,y,X,Y,W,H] of [[.48,.05,.81,.12,660,145],[.56,.051,.753,.117,420,115]]){
        const title=crop(canvas,w*x,h*y,w*X,h*Y,W,H);tiles.push(title);
        for(const mode of [lib.PSM.SPARSE_TEXT,lib.PSM.SINGLE_LINE]){
          await worker.setParameters({tessedit_pageseg_mode:mode});
          const data=(await worker.recognize(title)).data;
          const header=data.text.normalize("NFKC").replace(/[ᆞㆍ]/g,"").replace(/[^가-힣]/g,"");
          if(/견적|예상|추정|모의|가계산|세부|발급|안내/.test(header))return "";
          if(data.confidence>=55&&/계산서.{0,2}영수[증중]/.test(header)){proven=true;break;}
        }
        if(proven)break;
      }
      if(!proven)return "";
    }
    await worker.setParameters({tessedit_pageseg_mode:lib.PSM.SPARSE_TEXT,tessedit_char_whitelist:""});
    const label=crop(canvas,w*.11,h*.615,w*.23,h*.74,264,440);tiles.push(label);
    const matches=(await wordBoxes(worker,label)).filter(q=>q.word.replace(/\s+/g,"")==="합계"&&q.confidence>=60);
    if(matches.length!==1)return "";
    const row=locatedRow(geo,matches[0],w,h);if(!row)return "";
    const side=crop(canvas,w*.63,h*.125,w*.96,h*.275,520,270);tiles.push(side);
    const right=await wordBoxes(worker,side);
    const anchors=right.filter(q=>q.word==="진료비"&&q.x>62&&q.x<245&&q.y<132&&q.confidence>=55);
    if(anchors.length!==1)return "";
    const y=anchors[0].y;
    const v=right.filter(q=>q.x>350&&q.y>=y-8&&q.y<=y+29&&q.confidence>=55&&amount(q.word)!==null);
    const cells=geo.cols.slice(0,4).map((left,i)=>{
      const x0=left+5,x1=geo.cols[i+1]-4,shift=Math.round(geo.slope*((x0+x1)/2-.35*w));
      const y0=row.top+Math.max(4,Math.round(h*.0027))+shift,y1=row.bottom-Math.max(3,Math.round(h*.0024))+shift;
      return crop(canvas,x0,y0,x1,y1,Math.max(1,(x1-x0)*3),Math.max(1,(y1-y0)*3));
    });
    tiles.push(...cells);
    const packed=document.createElement("canvas");packed.width=480;packed.height=4*76;tiles.push(packed);
    const p=packed.getContext("2d");p.fillStyle="#fff";p.fillRect(0,0,480,packed.height);
    cells.forEach((c,i)=>p.drawImage(c,Math.max(8,464-c.width),i*76+Math.max(5,(76-c.height)/2)));
    const blank=cells.map(c=>inkRatio(c)<.011);
    await worker.setParameters({tessedit_pageseg_mode:lib.PSM.SPARSE_TEXT,tessedit_char_whitelist:"0123456789,"});
    const words=await wordBoxes(worker,packed);
    const digits=blank.map((isBlank,i)=>{
      const row=words.filter(q=>Math.floor(q.y/76)===i);
      if(isBlank&&!row.length)return 0;
      if(row.length===1&&row[0].confidence>=60)return amount(row[0].word);
      return null;
    });
    let agreed=v.length===1&&digits.every(n=>n!==null)&&digits.reduce((s,n)=>s+n,0)===amount(v[0].word);
    if(!agreed){
      // Re-read each box as one line and independently crop the printed gross.
      // No amount is derived by subtraction or assumed when the box shows ink.
      await worker.setParameters({tessedit_pageseg_mode:lib.PSM.SINGLE_LINE,tessedit_char_whitelist:"0123456789,"});
      for(let i=0;i<cells.length;i++){
        if(blank[i]){digits[i]=0;continue;}
        digits[i]=amount((await worker.recognize(cells[i])).data.text.trim());
      }
      const mid=v.length===1?v[0].y:y+13.5;
      const g=crop(side,clamp(338,0,519),clamp(mid-13,0,245),518,clamp(mid+14,12,270),360,62);tiles.push(g);
      const gross=amount((await worker.recognize(g)).data.text.trim());
      agreed=gross!==null&&digits.every(n=>n!==null)&&digits.reduce((s,n)=>s+n,0)===gross;
    }
    if(!agreed)return "";
    return [
      "진료비 계산서 영수증", "급여 본인부담금 "+digits[0], "공단부담금 "+digits[1],
      "급여 전액본인부담금 "+digits[2], "비급여 "+digits[3],
    ].join("\n");
  } finally {
    for(const tile of tiles)setWhite(tile);
    await worker.setParameters({tessedit_char_whitelist:""});
  }
}
