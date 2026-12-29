// PDF text geometry only. No filenames, page numbers or plan values determine a layout.
import {makeRow,metadata} from "./input.mjs";
import {issuer} from "./insurers.mjs";
import {norm,FAIL,money,num} from "./model.mjs";

const privateText=/피보험자|계약자(?!적립액)|설계사|설계번호|주민등록|생년월일|전화번호|주소|연락처|고객명|작성자|발행일|가입나이|담당자|성명|수익자|[가-힣*]{2,5}님|[가-힣][*＊][가-힣]|@|0(?:1[016789]|2|[3-6]\d)[- .]?\d{3,4}[- .]?\d{4}|\d{6}[- ]?[1-8*][\d*]{6}/;
const sensitive=s=>privateText.test(norm(s))||/\d{9,}/.test(s);
const sumLabel=/^(?:(?:총|월|월납|적용|초회|납입|적립|보장|보장성|합계)?보험료(?:의)?(?:합계|소계|총계|계)?|합계(?:보험료)?|소계|총계|계)(?:\(원\))?$/;

const mid=t=>t.x+t.w/2;
const join=parts=>parts.map(t=>t.s).join("");
const amountLabel=/^(?:보험가입금액|가입보험금액|가입금액|보장금액|보험금액|보험가입금|가입금|AMOUNT|SUMINSURED)(?:\(?(?:[억만천백]*원|KRW)\)?)?$/i;
const priceLabel=/^(?:보장|초회|월납입|월납|월|영업|납입|적용|기본|합계)?보험료(?:\(?(?:[만천]*원|월납)\)?)?$|^(?:MONTHLY|PREMIUM)(?:KRW)?$/i;
const titleLabel=/^(?:담보가입현황|(?:가입)?담보(?:명칭|명|내용|사항|내역)?|보장(?:명칭|명|항목|내용|내역|종목)|(?:가입)?특약(?:명칭|명)?|보험(?:의)?(?:종목|종류)|상품명(?:및특약명)?|보험상품명|주계약및특약명|보장내역및특약명|RIDER|COVERAGE|NAME)$/i;
const periods=/^(?:전기납|일시납|종신|전기간|\d+(?:년|세|개월)(?:납|만기|갱신)?)(?:[|/](?:종신|\d+(?:년|세)(?:만기)?))?$/;
const digits=/^(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?(?:원)?$/;
const val=/^(?:가입)?[0-9][0-9,.십백천만억]*원?$/;
const unit=/^(?:\((?:[억만천백]*원|KRW)\))$/i;
const endLabel=/^(?:보장(?:성)?보험료(?:합계|계)|보험료(?:합계|총계)|납입보험료|합계보험료|합계|총계)(?:\(원\))?([\d,]+)원?$/;
const stop=/^(?:※|▣|◆|▶|\*|주의사항|유의사항|[■□]?보장내용|보험금지급사유|해[약지]환급금(?:예시|안내)|[■□]?보장보험료합계|보험료합계|합계\d|납입보험료\d)/;
const instruction=/유의사항|보험금의지급|예시기준|청약철회|해[약지]환급금예시|보험가입시주의/;
export function pdfLines(tokens) {
  const lines=[];
  for(const t of tokens.slice().sort((a,b)=>a.y+a.h-b.y-b.h)){
    const y=t.y+t.h,l=lines.at(-1);
    if(l&&Math.abs(l.y-y)<Math.max(1,Math.min(t.h,l.h)*.34))l.parts.push(t);
    else lines.push({y,h:t.h,parts:[t]});
  }
  for(const l of lines){
    const parts=[];
    for(const t of l.parts.sort((a,b)=>a.x-b.x)){
      const last=parts.at(-1),gap=last?t.x-last.x-last.w:Infinity;
      if(last&&last.s===t.s&&Math.abs(last.x-t.x)<.45&&Math.abs(last.w-t.w)<.5)continue;
      if(last&&gap<Math.min(t.h,last.h)*.53){
        last.s+=(gap>.19*t.h?" ":"")+t.s;
        last.w=Math.max(last.w,t.x+t.w-last.x);
      }else parts.push({...t});
    }
    l.parts=parts;
    for(const t of parts)t.v=norm(t.s);
    l.s=join(parts);l.v=norm(l.s);
  }
  return lines;
}

export function readProfile(lines,meta,cover) {
  const txt=lines.map(l=>l.v).join(" ");
  const brand=issuer(txt.toUpperCase());
  if(brand&&!meta.company)meta.company=brand;
  // Use an exact, issuer-verified product family only with a matching life schedule.
  if(!meta.company&&/KB딱좋은0540건강보험/.test(txt)&&/보험의종류.{0,70}초회보험료/.test(txt))
    meta.company="KB라이프";
  for(const l of lines){
    if(sensitive(l.s))continue;
    if(/^(?:보험사|상품명|보험상품명|INSURER|PRODUCT|납입주기|단위)[:：]/i.test(l.v)&&l.v.length<130)
      metadata(l.s,meta);
    if(/^(?:월납|매월|월납입|연납|분기납|일시납)$/.test(l.v)||/(?:납입(?:주기|방법)|납입보험료|보험료|납기).{0,20}(?:월납|\(매월\)|일시납|연납|분기납)/.test(l.v)){
      const cycle=l.v.match(/월납|매월|일시납|연납|분기납/g)||[];
      if(cycle.length===1&&!meta.frequency)meta.frequency=cycle[0]==="매월"?"월납":cycle[0];
    }
  }
  if(!meta.frequency&&/(?:^|[^연일])월납/.test(txt)&&!/일시납|연납|분기납/.test(txt))meta.frequency="월납";
  for(const l of lines){
    const due=l.v.match(/(?:실납입보험료|납입보험료|실납보험료|실제납입보험료|할인후(?:초회)?보험료)[:：]?(\d{1,3}(?:,\d{3})+원?)(?![\d,])/);
    if(due&&!/예시|예상|가정/.test(l.v)&&l.v.length<125)meta.due=money(due[1]);
    const savings=l.v.match(/^적립보험료[:：]?([\d,]+원?)$/);
    if(savings)meta.savings=money(savings[1]);
  }
  if(!meta.product&&cover){
    const ix=lines.findIndex(l=>l.v.length<=105&&!sensitive(l.s)&&
      /(?:종신|건강|상해|종합|치아|운전자|암|연금|간편|정기|질병|재해|실손|보장|화재|어린이|생활|간병|손해)보험/.test(l.v)&&
      !/보험료|예시|가입안내|손해보험(?:주식회사|협회|이)|보험계약|합니다|입니다|약관|고객|가입제안서|에따라|상품설명서/.test(l.v));
    if(ix>=0){
      const title=[lines[ix]];
      if(/^무배당.{0,15}$/.test(lines[ix-1]?.v||"")&&!sensitive(lines[ix-1].s))title.unshift(lines[ix-1]);
      for(const l of lines.slice(ix+1,ix+4)){
        if(l.y-title.at(-1).y>title.at(-1).h*2.5||sensitive(l.s)||l.v.length>70||
          !/^(?:\(|\[|당\)|형\)|\d+%지급|해약환급금|무배당|제?\d+종)/.test(l.v))break;
        title.push(l);
      }
      const name=title.map(t=>t.s).join("").trim();
      if(!sensitive(name)&&!/(.{9,})\1/.test(norm(name)))meta.product=name;
    }
  }
}

function layout(lines,i){
  const l=lines[i],a=l.parts.find(t=>amountLabel.test(t.v));
  if(!a)return null;
  const near=lines.slice(Math.max(0,i-3),i+4).filter(t=>Math.abs(t.y-l.y)<l.h*1.85);
  const fields=[l,...near.filter(t=>t!==l)].flatMap(t=>t.parts);
  for(const line of near){
    for(let j=0;j<line.parts.length-1;j++){
      const a=line.parts[j];let v=a.v;
      for(const b of line.parts.slice(j+1,j+4)){
        v+=b.v;
        if(["구분","담보명","보험의종류","보험종류","납입및만기","보장명","가입담보","특약명"].includes(v))
          fields.push({...a,v,w:b.x+b.w-a.x});
      }
    }
  }
  const premium=fields.find(t=>priceLabel.test(t.v));
  let name=fields.find(t=>titleLabel.test(t.v));
  if(!name&&premium?.v==="적용보험료")name=fields.find(t=>t.v==="구분");
  if(!premium||!name||Math.abs(mid(a)-mid(premium))<l.h*1.5)return null;
  const labels=near.filter(t=>t===l||t.parts.some(p=>p===premium||p===name||unit.test(p.v)||/^(?:납입주기|보험기간|지급기간|납입기간)$/.test(p.v)));
  const cells=[...labels.flatMap(t=>t.parts),...fields.filter(t=>/^(?:구분|납입및만기)$/.test(t.v))];
  const personal=cells.filter(t=>/^(?:피보험자(?:명)?|계약자(?:명)?|가입자(?:명)?|고객명|성명|보험대상자|대상피보험자|가입자성명|피보험자성명)$/.test(t.v));
  const identifiers=[...personal,...cells.filter(t=>t.v==="보종코드")];
  const aux=identifiers.filter(t=>t.x>name.x).sort((a,b)=>a.x-b.x)[0];
  const exclude=identifiers.filter(t=>t.x<name.x).reduce((x,t)=>Math.max(x,t.x+t.w),0);
  const risk=personal.length>0;
  const term=cells.find(t=>/^(보험기간|보장기간|만기|보험만기|TERM)$/i.test(t.v))||cells.find(t=>t.v==="보험");
  const pay=cells.find(t=>/^(납입기간|납입기한|납기|보험료납입기간|PAY)$/i.test(t.v))||cells.find(t=>t.v==="납입");
  const both=cells.find(t=>/^(납입및만기|납기[·/]|납입[|/]보험기간|납입기간[·/])/i.test(t.v));
  const kind=cells.find(t=>t.v==="구분"&&t!==name);
  const ratio=cells.find(t=>t.v.includes("비중"));
  const extra=cells.find(t=>unit.test(t.v)&&Math.abs(mid(t)-mid(a))<a.w*.65);
  const label=a.v+(extra?.v||"");
  const desc=cells.find(t=>/보장내용|지급사유|지급조건|보험금지급|지급기준/.test(t.v)&&t!==name);

  const summary=!desc&&(!!term||!!pay||!!both||!!kind||/현황|가입담보/.test(name.v));
  if(cells.some(t=>/^(?:보험사|회사명|INSURER|COMPANY|주기|보장조건|지급조건|갱신여부)$/i.test(t.v))&&!risk)return null;
  return {a,premium,name,kind,risk,aux,exclude,term,pay,both,ratio,label,summary,desc,
    numbered:!!cells.find(t=>/^No\.?$/i.test(t.v))||!!both?.v.includes("|"),
    y:Math.max(...labels.map(t=>t.y)),h:l.h,first:l.y};
}
function readPair(line,h){
  const parts=line.parts,opts=[];
  const nums=parts.filter(t=>val.test(t.v)||/^(?:미가입|미기재|인식실패|-)$/.test(t.v));
  for(const a of nums){
    const da=Math.abs(mid(a)-mid(h.a));
    if(da>Math.max(6*h.h,h.a.w*1.35)||h.risk&&h.aux&&mid(a)<h.a.x-h.h)continue;
    for(const p of nums){
      if(a===p||!digits.test(p.v)&&!/^(?:미가입|미기재|인식실패|-)$/.test(p.v))continue;
      if((p.x-a.x)*(h.premium.x-h.a.x)<0)continue;
      if(h.ratio&&mid(p)>=h.ratio.x)continue;
      const dp=Math.abs(mid(p)-mid(h.premium));
      if(dp>Math.max(h.h*5.5,h.premium.w*1.25))continue;
      opts.push({a,p,cost:da+dp});
    }
  }
  return opts.sort((a,b)=>a.cost-b.cost)[0];
}
// Restore the logical name from the lines around one aligned pair. A separate
// person, age or code column is never a source for the name.
function namePart(line,h,edge,left){
  let parts=line.parts.filter(t=>t.x>=left&&t.x<edge&&mid(t)<edge);
  if(h.name.v==="보험의종류"&&/^(?:주계약|특약|제도성)$/.test(parts[0]?.v))parts=parts.slice(1);
  if(h.kind&&parts.length&&/^(?:특약|기본|선택|주계약|주보험|특별약관|의무|부가|구분)$/.test(parts[0].v))parts=parts.slice(1);
  if(h.kind&&h.both){
    const i=parts.findIndex(t=>/^\d+\.?$/.test(t.v));
    if(i>=0)parts=parts.slice(i+1);
  }
  const str=parts.map(t=>t.s).join(" ").trim();
  if((sensitive(str)&&!/계약자(?:적립?)?$/.test(str))||sumLabel.test(norm(str))||/^(?:보험료비중|가입시|가입설계서|보험기간|만기|표준체|우량체|가입나이|가입금액|적립보험료|계약사항|갱신계약|[·※◆■▶])/.test(str))return "";
  return str;
}
function readTerms(line,h,edge){
  const parts=line.parts.filter(t=>t.x>=edge-.1*h.h);
  let pay="",term="",frequency="",renew="";
  for(const t of parts){
    const s=t.v;
    if(/^(?:월납|일시납|연납|분기납|매월)$/.test(s)){frequency=s;continue;}
    if(/^\d+년납\(최대\d+세\)$/.test(s)){pay=s;continue;}
    if(/^전기납\(\d+년납\)$/.test(s)){pay=s;continue;}
    if(!periods.test(s)&&!/^\d+년납(?:종신|\d+(?:세|년)(?:만기)?)$/.test(s)&&!/^\d+Y$/i.test(s))continue;
    const pair=s.match(/^(\d+년(?:납)?|전기납|일시납)[/|]?(\d+(?:세|년)(?:만기)?|종신)$/);
    if(pair){pay=pair[1];term=pair[2];continue;}
    if(s.endsWith("갱신")){renew=s;if(h.both&&mid(t)<mid(h.both)){pay=s;continue;}}
    if(/납$/.test(s)||h.pay&&Math.abs(mid(t)-mid(h.pay))<Math.abs(mid(t)-mid(h.term||{x:0,w:0})))pay=s;
    else term=s;
  }
  return {pay,term,frequency,renew};
}
function readBlock(lines,head,source,meta,start,end,carry){
  const h=head,anchors=[],warnings=[];
  let total=null,closed=false;
  for(let i=start;i<end;i++){
    const l=lines[i];
    if(!carry&&l.y<=h.y)continue;
    const sum=l.v.match(endLabel);
    if(sum&&anchors.length){total=money(sum[1]);closed=true;break;}
    if(stop.test(l.v)&&anchors.length)break;
    if(instruction.test(l.v)||/^(?:적립보험료|할인보험료|계약자|보험료합계|보장보험료|피보험자|납입보험료|예시보험료|합계)/.test(l.v))continue;
    const pair=readPair(l,h);

    const a=pair?.a||l.parts.find(t=>val.test(t.v)&&t.v.endsWith("원")&&Math.abs(mid(t)-mid(h.a))<5*h.h);
    if(!a)continue;
    if(!anchors.length&&carry&&(l.y>carry.height*.32||Math.abs(mid(a)-carry.ax)>h.h*4))continue;
    if(anchors.length&&l.y-anchors.at(-1).l.y>h.h*8)break;
    if(h.risk&&!pair)continue;
    const p=pair?.p;
    if(p&&/^(?:만|억|원)/.test(p.v))continue;
    if(!p&&h.name.v!=="담보가입현황"&&!h.summary)continue;
    let edge=Math.min(a.x,p?.x??Infinity);
    if(h.aux)edge=Math.min(edge,h.aux.x-h.h*.45);
    if(h.both&&h.both.x<a.x){
      const pos=l.parts.find(t=>periods.test(t.v)||/^\d+년납/.test(t.v));
      edge=Math.min(edge,pos?.x||h.both.x-h.h);
    }
    if(h.desc&&h.desc.x<edge)edge=h.desc.x-h.h;
    if(h.risk&&h.aux&&edge>=h.a.x)continue;
    const left=Math.max(h.exclude,h.kind?h.kind.x-h.h*2:0);
    const terms=readTerms(l,h,edge);
    if(!p&&!namePart(l,h,edge,left))continue;
    anchors.push({a,p,l,edge,left,i,terms});
  }
  if(!anchors.length)return {rows:[],warnings};
  const out=[];
  for(const [idx,anchor] of anchors.entries()){
    const {l,a,p,edge,left,i,terms}=anchor;
    const prev=anchors[idx-1],next=anchors[idx+1];
    const lo=Math.max(carry?0:h.y,l.y-3.1*h.h,prev?(l.y+prev.l.y)/2:0);
    const hi=Math.min(l.y+3.1*h.h,next?(l.y+next.l.y)/2:Infinity);
    const fragments=[],termParts=[];
    let code="",condition="";
    const seq=h.numbered&&l.parts[0]?.v.match(/^(\d+)\.?$/);
    if(seq)code=seq[1];
    for(let z=Math.max(start,i-4);z<Math.min(end,i+5);z++){
      const line=lines[z];
      if(line.y<=lo||line.y>hi||line!==l&&Math.abs(l.y-line.y)>2.25*h.h)continue;
      if(line!==l&&(stop.test(line.v)||sumLabel.test(line.v)||endLabel.test(line.v)||line.parts.some(t=>t.x>edge+h.h&&digits.test(t.v))))continue;
      for(const t of line.parts){
        if(t.x<edge-h.h)continue;
        const s=t.v;
        const cycle=s.match(/^(\d+년)\/(\d+년갱신)$/);
        if(cycle){terms.pay=cycle[1];terms.term=terms.renew=cycle[2];}
        if(/^\(갱신종료:?\d+세\)$/.test(s))condition=s;
        if(/^(?:최초계약\d+년|갱신계약\d+년갱신|\(최대\d+세만기\))$/.test(s)){
          termParts.push(t.s);
          if(s.startsWith("갱신계약"))terms.renew=s.slice(4);
        }
        if(h.both&&line!==l&&/^\d+년갱신$/.test(s))terms.renew=terms.pay=s;
        if(h.both&&line!==l&&/^\d+세만기$/.test(s))terms.term=s;
      }
      const part=namePart(line,h,edge,left);
      if(/^\[자기부담금\]/.test(part)){condition=part;continue;}
      if(seq&&line===l&&part===seq[1])continue;
      if(!part||part.length>170||/^(?:\d+세|합계|제도성|계약자|적립보험료|총보험료|담보명|보험종류|보험의종류|상품명|보장명|보험가입금액|가입담보|특약명|구분|납입기간)$/.test(norm(part)))continue;
      if(line!==l&&/^(?:주계약|특약|제도성)$|서비스특약$/.test(norm(part)))continue;
      fragments.push(part);
    }
    let name=fragments.join("").trim();
    if(termParts.length)terms.term=termParts.join(" / ");
    if(h.numbered){
      const seq=name.match(/^(\d+)\.?\s+(?=\S)/);
      if(seq){code=seq[1];name=name.slice(seq[0].length);}
    }
    if(/^(?:주계약|특약)\s+(?=\S)/.test(name)&&h.name.v==="보험의종류")name=name.replace(/^(?:주계약|특약)\s+/,"");
    if(!name||sensitive(name)||/^(?:적립보험료|보험료합계|보장보험료|합계|소계|할인후|가입예시)/.test(norm(name))||!/[a-z가-힣]/i.test(name)){
      if(p)warnings.push((i+1)+"행 담보명 확인 필요");
      continue;
    }
    const keys=["name","amount","premium","pay","term","frequency","renew","code","condition"];
    const map=Object.fromEntries(keys.map((k,n)=>[k,n]));
    const labels=[h.name.v,h.label,h.premium.v,"납입기간","보험기간","납입주기","갱신","번호","보장조건"];
    const v=[name,a.v.replace(/^가입(?=\d)/,""),p?.v==="-"?"":p?.v||"",terms.pay,terms.term,terms.frequency,terms.renew,code,condition];
    const r=makeRow(map,labels,v,{...source,row:i+1},meta);
    if(!p||p.v==="-"){
      r.condition="개별 보험료 미기재 · 묶음 또는 공제 여부 확인";
      r.noSeparatePrice=true;
    }
    out.push(r);
    if(r.amount===FAIL||r.premium===FAIL)warnings.push((i+1)+"행 금액 확인 필요");
  }
  if(!out.length)return {rows:[],warnings};
  // Adjacent benefit breakdowns with one merged price remain separate. Do
  // not price each component or compare the single bill as a unit rate.
  for(let n=1;n+1<out.length;n++){
    const r=out[n],before=out[n-1],after=out[n+1];
    if(num(r.premium)&&before.noSeparatePrice&&after.noSeparatePrice&&
       r.amount===before.amount&&r.amount===after.amount&&
       [before,after].every(a=>norm(a.name).slice(0,6)===norm(r.name).slice(0,6))){
      r.sharedPrice=true;r.condition="묶음 보험료 · 세부 담보별 환산 제외";
    }
  }

  return {rows:out,warnings,closed,total,continuation:!closed?{head:h,ax:mid(anchors.at(-1).a)}:null};
}

export function schedule(lines,source,meta,carry,view){
  const headers=[];
  for(let i=0;i<lines.length;i++){
    const h=layout(lines,i);
    if(h&&!h.desc)headers.push({h,i});
  }
  if(!headers.length&&carry&&Math.abs(carry.width-view.width)<view.width*.04)
    headers.push({h:carry.head,i:-1});
  const rows=[],warnings=[];
  let continuation,closed=false,total=null;
  for(const [n,{h,i}] of headers.entries()){
    const block=readBlock(lines,h,source,meta,i+1,headers[n+1]?.i??lines.length,i<0?carry:null);
    if(!block.rows.length)continue;
    // A listed administrative rider can lack both price and face value.
    // Keep it separate from the last priced row, outside the premium sum.
    const last=block.rows.at(-1).source.row;
    const trailing=lines.slice(last,Math.min(last+5,headers[n+1]?.i??lines.length));
    if(trailing.some(l=>l.v==="제도성"||l.v==="제도성특약")){
      for(const [index,line] of trailing.entries()){
        if(!/^[가-힣A-Za-z0-9()·]{4,60}서비스특약$/.test(line.v)||sensitive(line.v))continue;
        const service=makeRow({name:0,amount:1,premium:2,condition:3},["특약명","가입금액","보험료","보장조건"],
          [line.s,"","","제도성 특약 · 개별 보험료 미기재"],{...source,row:last+index+1},meta);
        service.noSeparatePrice=true;
        block.rows.push(service);
      }
    }
    if(i<0&&!block.rows.some(r=>num(r.amount)&&num(r.premium)))continue;
    rows.push(...block.rows);warnings.push(...block.warnings);
    continuation=block.continuation&&{...block.continuation,width:view.width,height:view.height};
    closed=block.closed;total=block.total;
  }
  return {rows,warnings,closed,continuation,total,hasHead:headers[0]?.i>=0};
}
export function cleanRows(table){
  const safe=table.rows.filter(r=>![r.company,r.product,r.name,r.condition,r.pay,r.term,r.code].some(v=>sensitive(v||""))&&
    !sumLabel.test(norm(r.name))&&(!r.source.ocr||!/^([가-힣]{2,4}|\d+)$/.test(norm(r.name))||/암|치료|진단|수술|입원|사망|상해|실손|보험|장해|계약|특약|주보험/.test(r.name)));
  if(safe.length<table.rows.length)table.warnings.push("개인정보 또는 요약 행을 제외했습니다.");
  return {...table,rows:safe};
}
