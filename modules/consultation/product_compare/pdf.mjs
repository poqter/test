import {num,fmt,won,man,delta,lines,subtotal,selected,sumText,CAUTION,UNKNOWN} from "./model.mjs";
import {canvas} from "./grid.mjs";
const inks=["#6651a2","#876011","#107577"],tints=["#f1edfa","#fff3dc","#e7f4f2"];
const navy="#182e47",muted="#506882",orange="#9e460b",green="#006448",teal="#0d7778";
const W=1120,H=792;
function pagesFor(model,groups,onlySelected){
  const pages=[];
  for(let i=0;i<model.plans.length;i+=3){
    const plans=model.plans.slice(i,i+3);
    const items=groups.flatMap(g=>lines(g,plans).map(cells=>({g,cells})));
    for(let j=0;j<items.length;j+=8)pages.push({plans,items:items.slice(j,j+8),onlySelected});
  }
  return pages;
}
function draw(c,sheet,page,count,warning){
  const ctx=c.getContext("2d");
  ctx.scale(c.width/W,c.height/H);
  const rect=(x,y,w,h,color)=>{ctx.fillStyle=color;ctx.fillRect(x,y,w,h);};
  function label(s,x,y,w,size=12,color=navy,align="left",weight=600){
    ctx.fillStyle=color;ctx.textAlign=align;ctx.textBaseline="middle";
    ctx.font=weight+" "+size+'px "WorkspaceLocal","Noto Sans CJK KR","Malgun Gothic","Apple SD Gothic Neo",sans-serif';
    const text=String(s??"");
    let out=text;
    if(ctx.measureText(out).width>w){
      let a=0,b=out.length;
      while(a+1<b){const i=(a+b)>>1;if(ctx.measureText(text.slice(0,i)+"…").width>w)b=i;else a=i;}
      out=text.slice(0,a)+"…";
    }
    ctx.fillText(out,x,y,w);
  }
  const {plans,items,onlySelected}=sheet;
  const left=30,end=W-left,head=286,cw=(end-head-left)/plans.length;
  rect(0,0,W,H,"white");
  label("HWARANG WORKSPACE    /    상품자료 비교",left,24,530,13,muted);
  label("보험료 차이, 한눈에 비교하기",left,54,680,29,navy,"left",800);
  label("보험사별 특약 비교    ·    "+page+" / "+count,end,30,340,14,navy,"right");
  label(warning?"인식 및 미확인 항목 확인 필요":"원안 기준   /   비례 환산 참고",end,55,350,12,warning?orange:muted,"right");
  rect(left,74,end-left,2,navy);
  label(onlySelected?"선택 월보험료":plans.some(p=>p.rows.some(r=>r.source.document))?"담보 월보험료 합계":"전체 원안 월보험료",left+6,97,258,15);
  label(onlySelected?"필수 주계약·의무부가·최소보험료 확인 필요":"원안에 기재된 월납액 기준 · 확인분 합계",left+6,119,274,11,muted);
  rect(left,144,head,33,"#203954");
  label("보장 항목  /  환산 기준금액",left+12,161,head-24,14,"white");
  for(const [j,p] of plans.entries()){
    const x=left+head+cw*j,color=inks[p.index%3];
    const list=onlySelected?selected(p.rows):p.rows;
    const {missing}=subtotal(list);
    rect(x+3,83,cw-7,52,tints[p.index%3]);
    const bill=!onlySelected&&list.find(r=>num(r.due));
    const note=bill&&bill.due!==subtotal(list).sum?" · 원문 납입액 "+won(bill.due):"";
    label(p.company+note,x+12,97,cw-24,note?11:14,color);
    label(missing?missing+"건 제외":"",x+12,118,cw*.35,10,orange);
    label(sumText(list),x+cw-14,117,cw*.64,21,navy,"right",800);
    rect(x,144,cw,33,color);
    label(p.company+" · "+(p.index+1),x+cw/2,161,cw-20,15,"white","center",800);
  }
  for(const [i,{g,cells}] of items.entries()){
    const y=177+i*66;
    rect(left,y,end-left,66,i%2?"#f2f6fa":"#ffffff");
    label(g.scopeText+"  ·  "+g.group,left+11,y+11,head-20,11,muted);
    label(g.name,left+11,y+27,head-20,15,navy,"left",700);
    label("환산 기준  "+fmt(g.base)+"만원",left+11,y+43,head-20,12,"#18558d");
    label([g.cells.length>1?g.judgment:"",g.differenceLabel,g.unclear?"미확인 사항 있음":"",!g.different&&!g.unclear?"약관·지급조건 확인":""].filter(Boolean).join("  ·  "),left+11,y+57,head-20,10,orange);
    for(const [j,cell] of cells.entries()){
      const x=left+head+cw*j,color=inks[plans[j].index%3];
      rect(x,y,1,66,"#ccd6e1");
      if(!cell){label("비교 자료 없음",x+cw/2,y+32,cw-24,12,"#8293a8","center");continue;}
      const {r,low,value,width}=cell;
      label("원안 "+man(r.amount),x+12,y+11,cw*.51,11,muted);
      label(won(r.premium)+(r.monthly?"":" · 주기 확인"),x+cw-12,y+11,cw*.4,12,navy,"right");
      if(low)rect(x+10,y+20,48,17,"#d4f5e6");
      label(low?"최저":delta(cell),x+13,y+29,cw*.42,12,low?green:color);
      label(num(value)?won(value):"—",x+cw-12,y+28,cw*.53,18,low?green:navy,"right",800);
      rect(x+12,y+40,cw-24,5,"#dfe6ed");rect(x+12,y+40,(cw-24)*width/100,5,color);
      const summary=[...cell.strengths,cell.evidence,r.pay,r.term,r.renew].filter(Boolean);
      const notes=r.notes??r.condition;
      const conditions=[...summary,notes===cell.times.text?"":notes,r.facts?.diseases,r.facts?.trigger,
        !cell.evidence&&!r.condition?"지급조건 미확인":""].filter(Boolean).join(" / ");
      label(conditions,x+cw/2,y+51,cw-16,10,cell.strengths.length?green:r.renew===UNKNOWN||g.different?orange:muted,"center");
      label(r.name,x+cw/2,y+61,cw-16,9,muted,"center");
    }
  }
  rect(left,708,end-left,1,navy);
  label("확인한 자료 기준입니다. 막대는 환산보험료, +금액은 최저 대비 차액입니다. 조건 표시는 약관과 대조해 주세요.",left,721,1058,11,muted);
  label(CAUTION,left,738,1058,12,navy);
  for(const [i,p] of plans.entries())label((p.index+1)+" · "+p.company+"   /   "+p.product,left,752+12*i,1055,10,inks[p.index%3]);
}
export async function pdf(model,groups,pdfLib,warning=false,onlySelected=false){
  const pages=pagesFor(model,groups,onlySelected);
  if(!pages.length)throw Error("empty");
  await document.fonts?.load('700 14px "WorkspaceLocal"', "보장").catch(()=>{});
  await document.fonts?.ready;
  const out=await pdfLib.PDFDocument.create();
  out.setTitle("화랑 WORKSPACE 상품자료 비교");
  for(const [i,page] of pages.entries()){
    const c=canvas(W*2,H*2);
    try{
      draw(c,page,i+1,pages.length,warning||page.items.some(({g})=>g.cells.some(({r})=>r.source.ocr&&!r.reviewed)));
      const blob=await new Promise(resolve=>c.toBlob(resolve,"image/jpeg",.94));
      const img=await out.embedJpg(await blob.arrayBuffer());
      const p=out.addPage([841.89,595.28]);
      p.drawImage(img,{x:0,y:0,width:841.89,height:595.28});
    }finally{c.width=c.height=0;}
  }
  return out.save();
}
