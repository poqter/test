// Some digital hospital forms draw their labels rather than embedding text. This
// adapter never trusts a row position by itself: require the form title (OCR or
// native), independently printed billed/copay/insurer totals, and table rows.
const UNKNOWN = {kind:"unknown"};
const compact = value => value.normalize("NFKC").replace(/[ᆞㆍ]/g, "").replace(/[^\p{L}\p{N}]/gu, "");
const labeled = amounts => ["급여 본인부담금","공단부담금","급여 전액본인부담금","비급여"]
  .map((name,i)=>name+" "+amounts[i]).join("\n");
const equal = (a,b) => a.every((n,i)=>n===b[i]);
const sum = a => a.reduce((s,n)=>s+n,0);
function integer(text){
  const s=text.replace(/\s/g,"").replace(/−/g,"-");
  if(!/^-?(?:\d{1,10}|\d{1,3}(?:,\d{3}){1,3})$/.test(s))return null;
  return Number(s.replace(/,/g,""));
}
const detailTitle = /^진료비세부(?:산정)?내역/;
const itemKind = /^(?:진찰료|입원료|식대|투약|주사료|마취료|처치및수술료|검사료|영상진단료|방사선치료료|치료재료대|재활및물리치료료|정신요법료|전혈및혈액성분제제료|기타의료서비스|선별급여|비급여|기타|치과|응급|선택진료)/;
const rowDate = /\b20\d\d[-.]\d\d[-.]\d\d\b/;
function detailTotals(rows){
  const totalNames = ["계","끝수처리조정금액","합계"];
  const triples=totalNames.map(name=>rows.flatMap(row=>{
    const m=row.match(/^([^\d,−-]+?)\s+(-?[\d,][\d ,−-]*)$/);
    if(!m || compact(m[1])!==name)return [];
    const a=m[2].split(/\s{2,}/).map(integer);
    return a.length===5 && a.every(n=>n!==null) && a[0]===sum(a.slice(1)) ? [a] : [];
  }));
  if(triples.some(group=>group.length!==1))return null;
  const [[subtotal],[changes],[total]]=triples;
  if(total.some(n=>n<0) || !equal(subtotal.map((n,i)=>n+changes[i]),total))return null;
  return total.slice(1);
}
export function mixedTextReceipt(text){
  const rows=text.trim().split(/\r?\n/).filter(r=>r.trim()).map(r=>r.trim());
  const head=compact(rows[0]??"");
  const all=compact(text);
  if (/^(입퇴원확인서|통원확인서|수술확인서|진단서|소견서|입원확인서|퇴원확인서)/.test(head))
    return {kind:"nonreceipt",reason:"certificate"};
  if (rows.slice(0,2).some(row=>/^일반사항안내/.test(compact(row))) && all.includes("세부내역서") && all.includes("끝수처리"))
    return {kind:"nonreceipt",reason:"instructions"};
  if (/^신청인/.test(head) && rows.length<=8 && /진료비계산서영수증세부산정내역을발급합니다/.test(all))
    return {kind:"nonreceipt",reason:"issuance"};
  const charges=rows.filter(row=>itemKind.test(compact(row)) && rowDate.test(row.split(/\s{2,}/).slice(1,2).join("").replace(/\s/g,"")) &&
    row.split(/\s{2,}/).slice(-4).every(n=>integer(n)!==null)).length;
  if(detailTitle.test(head) || charges>=2){
    const amounts=detailTotals(rows);
    return {kind:"nonreceipt",reason:"itemized", ...(amounts?{amounts}: {})};
  }
  return UNKNOWN;
}
const receiptTitle = /진료비계산서(?:및)?영수[증중]/;
const normalized = (items, [x0,y0,x1,y1]) => items.flatMap(item=>{
  const text = item.str?.trim();
  const [,,,,start,base]=item.transform??[];
  if(!text || !Number.isFinite(start) || !Number.isFinite(base) || !Number.isFinite(item.width))return [];
  return [{text, x:(start-x0)/(x1-x0), end:(start+item.width-x0)/(x1-x0), y:(y1-base)/(y1-y0)}];
});
function at(items,y,x,width=.024){
  const series=items.filter(t=>Math.abs(t.y-y)<.004 && t.x>=x-.155 && t.end<=x+.004)
    .sort((a,b)=>a.x-b.x);
  if(!series.length || Math.abs(series.at(-1).end-x)>width)return null;
  let begin=series.length-1;
  while(begin>0 && series[begin].x-series[begin-1].end<=.012)begin--;
  return integer(series.slice(begin).map(t=>t.text).join(""));
}
export function mixedReceiptCandidate(items,view){
  if(!view || view.length!==4 || (view[2]-view[0])/(view[3]-view[1])<.67 ||
     (view[2]-view[0])/(view[3]-view[1])>.75)return null;
  const data=normalized(items,view);
  const columns=[.286,.419,.564,.709], total=columns.map(x=>at(data,.61,x));
  if(total.some(n=>n===null || n<0) || sum(total)===0)return null;
  const [bill,paidByInsurer,paidByPatient]=[.146,.173,.200].map(y=>at(data,y,.966));
  if(bill!==sum(total) || paidByInsurer!==total[1] || paidByPatient!==bill-paidByInsurer)return null;
  // Same four aligned cells in the vertical source table, not four arbitrary
  // amounts that happen to add up to the printed total.
  if([.166,.179,.193,.206,.570,.583].some(y=>columns.some(x=>at(data,y,x)===null)))return null;
  return total;
}
export function confirmMixedReceipt(candidate, title){
  return candidate && receiptTitle.test(compact(title))
    ? {kind:"receipt",text:"진료비 계산서 영수증\n"+labeled(candidate)}
    : UNKNOWN;
}

export function mixedScanHeading(text){
  const title = compact(text);
  if (receiptTitle.test(title)) return UNKNOWN;
  if (/진료비세부(?:산정)?내역/.test(title))return {kind:"nonreceipt",reason:"itemized"};
  if (/(?:^|\n)\s*처\s*방\s*전(?:\s*[（(]\s*(?:환자|약국)(?:\s*보관용)?\s*[）)])?[^\S\n]*(?:\n|$)/.test(text))return {kind:"nonreceipt",reason:"prescription"};
  if (/(?:^|\n)\s*(?:진\s*단\s*서|입\s*[.·]?\s*퇴\s*원\s*확\s*인\s*서|수\s*술\s*확\s*인\s*서|통\s*원\s*확\s*인\s*서)\s*(?:\n|$)/.test(text))
    return {kind:"nonreceipt",reason:"certificate"};
  return UNKNOWN;
}

const scanCells=[
  [.120,.598,.180,.614], [.230,.598,.313,.614], [.324,.598,.416,.614],
  [.425,.598,.514,.614], [.523,.598,.622,.614], [.790,.181,.894,.202],
  [.792,.215,.892,.235],
];
function paintCrop(from,to,rect,x,y,width,height){
  const w=from.width,h=from.height;
  to.getContext("2d").drawImage(from,Math.floor(w*rect[0]),Math.floor(h*rect[1]),
    Math.floor(w*rect[2])-Math.floor(w*rect[0]),Math.floor(h*rect[3])-Math.floor(h*rect[1]),x,y,width,height);
}
function whiteCanvas(width,height){
  const c=document.createElement("canvas");
  c.width=width; c.height=height;
  c.getContext("2d").fillStyle="white";
  c.getContext("2d").fillRect(0,0,width,height);
  return c;
}
export function mixedCrop(canvas, rect, targetLongest=1050){
  const w=(rect[2]-rect[0])*canvas.width,h=(rect[3]-rect[1])*canvas.height;
  const scale=Math.min(2,targetLongest/Math.max(w,h));
  const c=whiteCanvas(Math.max(1,Math.round(w*scale)), Math.max(1,Math.round(h*scale)));
  paintCrop(canvas,c,rect,0,0,c.width,c.height);
  return c;
}
export const mixedReceiptTitleRect=[.47,.013,.77,.044];
export const mixedScanHeadingRect=[.10,.02,.91,.16];

export function compactScanValues(tsv){
  const fields=Array.from({length:7},()=>[]);
  for(const row of tsv.split("\n").slice(1)){
    const t=row.split("\t");
    if(t[0]!=="5"||!t[11]?.trim())continue;
    const x=Number(t[6])+Number(t[8])*.5, y=Number(t[7])+Number(t[9])*.5;
    const gx=Math.floor(x/175), gy=Math.floor(y/90);
    if(gx<0||gx>2||gy<0||gy>2||!fields[gy*3+gx])continue;
    fields[gy*3+gx].push({x,conf:Number(t[10]),text:t[11].trim()});
  }
  const label=compact(fields[0].sort((a,b)=>a.x-b.x).map(t=>t.text).join(""));
  // The total cell prints widely spaced syllables, sometimes OCR's first
  // is a stray Latin glyph. The title and both right-hand totals are still
  // compulsory; anything other than these narrow variants is rejected.
  if(!/^(?:합|[aA합]?계|합계)$/.test(label) || !fields[0].some(t=>t.conf>=65))return null;
  const values=fields.slice(1).map((cell,i)=>{
    if(!cell.length)return null;
    // The gross is separately reconstructed from four amounts; only with
    // an exact total label can that redundant field accept a lower OCR score.
    const threshold=i===4&&label==="합계"?50:62;
    if(cell.some(t=>t.conf<threshold))return NaN;
    return integer(cell.sort((a,b)=>a.x-b.x).map(t=>t.text).join(""))??NaN;
  });
  const [person,insurer,full,other,gross,patient]=values;
  if(values.some(Number.isNaN) || [person,insurer,other,gross,patient].some(n=>n===null||n<0) ||
    (full!==null && full<0) || gross!==person+insurer+(full??0)+other) return null;
  // Some hospitals round the printed patient amount down to a hundred won.
  if(patient>gross-insurer || gross-insurer-patient>=100)return null;
  return [person,insurer,full??0,other];
}

// recognize(crop, "line"|"sparse", wantsTsv) is an on-device OCR callback.
export async function readCompactScanReceipt(canvas, recognize){
  const ratio=canvas.width/canvas.height;
  if(ratio<.67||ratio>.75)return UNKNOWN;
  const row=whiteCanvas(550,320), head=whiteCanvas(360,64);
  try{
    paintCrop(canvas,head,[.515,.064,.770,.096],0,0,360,64);
    const title=await recognize(head,"line",false);
    if(!receiptTitle.test(compact(title)))return UNKNOWN;
    for(const [width,height] of [[140,42],[124,35]]){
      row.getContext("2d").fillRect(0,0,row.width,row.height);
      scanCells.forEach((rect,i)=>paintCrop(canvas,row,rect,10+(i%3)*175,10+Math.floor(i/3)*90,width,height));
      const values=compactScanValues(await recognize(row,"sparse",true));
      if(values){
        const receipt=confirmMixedReceipt(values,title);
        return {...receipt,visit:compactCheckedVisit(canvas)};
      }
    }
    return UNKNOWN;
  }finally {row.width=row.height=head.width=head.height=0;}
}

// Widely spaced certificate title glyphs work in single-line mode rather
// than sparse OCR. Coordinates are generic bands, not document identities.
export const mixedScanHeadingBands=[
  [.27,.025,.74,.075],
  [.33,.045,.67,.09],
  [.33,.120,.67,.153],
];

export function nativeReceiptVisit(native){
  const heading = compact(native.split(/\r?\n/).find(row=>row.trim())??"");
  return heading==="외래"?"outpatient":/^(?:입원|퇴원)$/.test(heading)?"inpatient":null;
}

function compactCheckedVisit(canvas){
  const ctx=canvas.getContext("2d");
  const {width:w,height:h}=canvas;
  const x0=Math.floor(w*.21),y0=Math.floor(h*.065);
  const {data,width:rw}=ctx.getImageData(x0,y0,Math.ceil(w*.10),Math.ceil(h*.04));
  const black=(x,y)=>{
    const i=((y-y0)*rw+x-x0)*4;
    return data[i+3]>160&&data[i]<140&&data[i+1]<140&&data[i+2]<140;
  };
  const px=n=>Math.round(w*n), py=n=>Math.round(h*n);
  function measure(x1,y1,x2,y2){
    let sum=0,pix=0;
    for(let y=y1;y<y2;y++)for(let x=x1;x<x2;x++,pix++)sum+=black(x,y);
    return pix?sum/pix:0;
  }
  const ratings=[];
  for(const sx of [.2165,.2857]){
    const left=px(sx),right=px(sx+.0134), inset=Math.max(2,px(.0018));
    const found=[];
    for(let top=py(.067);top<=py(.083);top++){
      const bottom=top+py(.0091);
      const borders=[
        measure(left+inset,top,right-inset,top+2),
        measure(left+inset,bottom,right-inset,bottom+2),
        measure(left-inset,top+inset,left+inset,bottom-inset),
        measure(right-inset,top+inset,right+inset,bottom-inset),
      ];
      if(borders.every(f=>f>.36))found.push({top,bottom,quality:sum(borders)});
    }
    found.sort((a,b)=>b.quality-a.quality);
    if(!found.length)return null;
    const {top,bottom}=found[0];
    const ink=measure(left+inset,top+inset,right-inset,bottom-inset);
    if(ink>=.12 && ink<.45)ratings.push({top,checked:true});
    else if(ink<.055)ratings.push({top,checked:false});
    else return null;
  }
  if(Math.abs(ratings[0].top-ratings[1].top)>py(.003) || ratings[0].checked===ratings[1].checked)return null;
  return ratings[0].checked?"outpatient":"inpatient";
}
