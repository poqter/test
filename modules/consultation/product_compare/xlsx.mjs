import {num,fmt,classify,sumText,subtotal,eligible,selected,canScale,origin,issues,lines,CAUTION,TERMS,UNKNOWN,won} from "./model.mjs";
const colors=["6751A1","886115","097576"],pastels=["F0EBFA","FFF3D9","E4F4F1"];
const ns="http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const rel="http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const xml=s=>String(s??"").replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g,"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const idx=n=>(n>26?idx(Math.floor((n-1)/26)):"")+String.fromCharCode(65+(n-1)%26);
function styles(){
  const palette=["142D46","FFFFFF","597088","12578D","A14A11","067157",...colors];
  const fonts=palette.map((c,i)=>'<font>'+(i===2?"":"<b/>")+'<sz val="'+(i===2?9:11)+'"/><color rgb="FF'+c+'"/><name val="맑은 고딕"/></font>');
  const fills=["1C364F","F2F6FA","E6EEF6","FFEFDA","E0F5E9","E5F3FF",...colors,...pastels].map(c=>'<fill><patternFill patternType="solid"><fgColor rgb="FF'+c+'"/><bgColor indexed="64"/></patternFill></fill>');
  const xf=(font,fill=0,fmt=0,align="center")=>'<xf xfId="0" numFmtId="'+fmt+'" fontId="'+font+'" fillId="'+fill+'" borderId="1" applyAlignment="1" applyFill="1" applyNumberFormat="1" applyFont="1"><alignment horizontal="'+align+'" vertical="center" wrapText="1"/></xf>';
  const formats=[xf(0),xf(1,2),xf(2,3,0,"left"),xf(0,4),xf(4,5),xf(3,7,3),xf(5,6,3),
    xf(0,0,3),xf(0,3,3),xf(3,0,3),xf(3,3,3),xf(0,0,0,"left"),xf(0,3,0,"left"),
    ...colors.map((_,i)=>xf(1,8+i)),...colors.map((_,i)=>xf(6+i,11+i)),...colors.map((_,i)=>xf(6+i,0,0,"left")),xf(4,5,165),xf(3,0,164),xf(3,3,164),xf(3,7,164)];
  return '<styleSheet xmlns="'+ns+'"><numFmts count="2"><numFmt numFmtId="164" formatCode="#,##0.####"/><numFmt numFmtId="165" formatCode="&quot;+&quot;#,##0;[Red]-#,##0;0"/></numFmts><fonts count="'+fonts.length+'">'+fonts.join("")+'</fonts><fills count="'+(fills.length+2)+'"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'+fills.join("")+'</fills><borders count="2"><border/><border><bottom style="thin"><color rgb="FFD9E2EC"/></bottom></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="'+formats.length+'">'+formats.join("")+'</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles><dxfs count="1"><dxf><font><b/><color rgb="FF056845"/></font><fill><patternFill patternType="solid"><bgColor rgb="FFD9F5E7"/></patternFill></fill></dxf></dxfs></styleSheet>';
}
function sheet(widths,freeze,top){
  const rows=[],merges=[],extras=[];
  function row(height=26){rows.push({height,cells:[]});return rows.length;}
  function put(i,val,style=0,n=1,formula=""){
    const r=rows.length,ref=idx(i)+r;
    const current=rows.at(-1);
    if(i<=(current.last||0))throw Error("overlap");
    current.last=i+n-1;
    if(n>1)merges.push(ref+":"+idx(i+n-1)+r);
    const string=typeof val!=="number";
    if(!string&&!Number.isInteger(val)){
      if(style===9||style===10)style+=14;
      else if(style===5)style=25;
    }
    rows.at(-1).cells.push('<c r="'+ref+'" s="'+style+'" t="'+(string?(formula?"str":"inlineStr"):"n")+'">'+
      (formula?"<f>"+xml(formula)+"</f>":"")+(string&&!formula?'<is><t xml:space="preserve">'+xml(val)+'</t></is>':"<v>"+xml(val)+"</v>")+"</c>");
  }
  function wide(msg,style=2,ht=25){row(ht);put(1,msg,style,widths.length);}
  function done(){
    return '<worksheet xmlns="'+ns+'"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><sheetViews><sheetView workbookViewId="0" showGridLines="0"><pane xSplit="'+freeze+'" ySplit="'+top+'" topLeftCell="'+idx(freeze+1)+(top+1)+'" activePane="bottomRight" state="frozen"/></sheetView></sheetViews><cols>'+
      widths.map((w,i)=>'<col min="'+(i+1)+'" max="'+(i+1)+'" width="'+w+'" customWidth="1"/>').join("")+
      '</cols><sheetData>'+rows.map(({height,cells},i)=>'<row r="'+(i+1)+'" ht="'+height+'" customHeight="1">'+cells.join("")+'</row>').join("")+'</sheetData>'+
      '<mergeCells count="'+merges.length+'">'+merges.map(m=>'<mergeCell ref="'+m+'"/>').join("")+'</mergeCells>'+extras.join("")+
      '<printOptions horizontalCentered="1"/><pageMargins left="0.3" right="0.3" top="0.45" bottom="0.45" header="0.2" footer="0.2"/><pageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/></worksheet>';
  }
  return {row,put,wide,extras,done};
}
function matrix({plans,groups,rows},scaled,warn){
  const span=scaled?3:2,cols=scaled?[27,17]:[17,32];
  const {row,put,wide,done,extras}=sheet([...cols,...plans.flatMap(()=>scaled?[16,15,19]:[17,17])],2,5);
  wide("HWARANG WORKSPACE    /    "+(scaled?"보험료 차이, 한눈에 비교하기":"보험사별 특약 비교")+"     ·     원본 "+rows.length+"건",1,34);
  wide((warn?"자료 확인 필요  ·  ":"")+(scaled?CAUTION:"표시 금액은 월납 기준입니다.  — 는 비교 행에 해당 자료 없음  ·  원본명과 위치는 조합 설계에서 확인하세요."),warn?4:2);
  const schedules=rows.some(r=>r.source.document);
  row(schedules?54:34);put(1,schedules?"담보 월보험료 합계 / 확인분":"원안 월보험료  /  금액 확인분",3,2);
  for(const p of plans){
    const {missing}=subtotal(p.rows);
    const bill=p.rows.find(r=>num(r.due));
    const due=bill&&bill.due!==subtotal(p.rows).sum?"\n원문 납입액 "+won(bill.due):"";
    put(3+span*p.index,sumText(p.rows)+" · "+p.rows.length+"건"+(missing?" / "+missing+"건 제외":"")+due,16+p.index%3,span);
  }
  row(33);put(1,scaled?"보장 항목":"보장군",1);put(2,scaled?"기준 (만원)":"특약명",1);
  for(const p of plans)put(3+p.index*span,p.company+"  ·  "+(p.index+1),13+p.index%3,span);
  row(27);put(1,scaled?"파란 칸에서 기준금액 변경":"원안 금액과 납입·보장·갱신 조건",3,2);
  for(const p of plans)(scaled?["환산 (원)","차액 (원)","비교 막대"]:["가입 (만원)","월보험료 (원)"]).forEach((s,i)=>put(3+p.index*span+i,s,16+p.index%3));
  let zebra=0,first=6;
  for(const g of groups){
    const bands=lines(g,plans);
    const refs=[];
    bands.forEach((cells,j)=>cells.forEach((c,i)=>{if(c&&canScale(c.r))refs.push(idx(3+i*span)+(first+2*j));}));
    const min="MIN("+refs.join(",")+")",max="MAX("+refs.join(",")+")";
    for(const [j,cells] of bands.entries()){
      const n=row(43),z=zebra++%2;
      put(1,g.scopeText+"\n"+(scaled?g.name:g.section),3);
      if(!scaled)put(2,g.name,11+z);
      else put(2,g.base,j?9:5,1,j?"B"+first:"");
      for(const [i,c] of cells.entries()){
        const col=3+i*span;
        if(!c){put(col,"—",2,span);continue;}
        const r=c.r;
        if(!scaled){
          put(col,num(r.amount)?r.amount/10000:r.amount,9+z);
          put(col+1,r.monthly?r.premium:won(r.premium)+" · 주기 확인",7+z);
        }else if(num(c.value)){
          const ref=idx(col)+n,base="$B$"+first;
          put(col,c.value,7+z,1,'IF(AND(ISNUMBER('+base+'),'+base+'>0),ROUND('+r.premium+'*'+base+'*10000/'+r.amount+',0),"")');
          if(g.rankBlocked){put(col+1,"조건 확인",4,2);continue;}
          put(col+1,c.delta,22,1,'IF(ISNUMBER('+ref+'),'+ref+'-'+min+',"")');
          put(col+2,"▰".repeat(Math.round(c.width*.1)),19+i%3,1,'IFERROR(REPT("▰",ROUND('+ref+'*10/'+max+',0)),"")');
          if(refs.length>1)extras.push('<conditionalFormatting sqref="'+ref+'"><cfRule type="expression" dxfId="0" priority="'+(extras.length+1)+'"><formula>AND(ISNUMBER('+ref+'),'+ref+'='+min+')</formula></cfRule></conditionalFormatting>');
        }else put(col,"환산 제외",4,span);
      }
      row(Math.min(280,58+14*Math.max(...cells.map(c=>c?Math.floor((c.r.name.length+c.r.condition.length+c.strengths.join(" · ").length+c.evidence.length)/19):0))));
      put(1,[g.cells.length>1?g.judgment:"",g.differenceLabel,g.unclear?"미확인 항목 있음":""].filter(Boolean).join("  /  ")||"세부 약관 확인",g.different?4:2,2);
      cells.forEach((c,i)=>{
        if(!c)return;
        const r=c.r,terms=[...c.strengths,c.evidence,r.pay,r.term,r.renew,r.condition].filter(Boolean).join(" / ");
        put(3+span*i,r.name+"\n"+(scaled?"원안 "+(num(r.amount)?fmt(r.amount/10000)+"만원":r.amount)+" · "+won(r.premium)+"\n":"")+terms,
          r.renew===UNKNOWN||g.different?4:2,span);
      });
    }
    first+=2*bands.length;
  }
  return done();
}
function combinations({plans,rows,groups},warn) {
  const byRow=new Map();
  for(const g of groups)for(const c of g.cells)byRow.set(c.r,{g,c});
  const fields=Object.entries({tier:"수술종별",schedule:"수술분류표",times:"지급횟수",diseases:"대상질병",kcd:"질병코드",
    target:"보장대상",trigger:"지급사유",facility:"의료기관",except:"제외사항",waiting:"면책기간",reduction:"감액기간",
    limit:"갱신만기",cycle:"갱신주기"}).filter(([key])=>rows.some(r=>r.facts?.[key]));
  const start=6+plans.length,last=start+rows.length-1;
  const {row,put,wide,done,extras}=sheet([11,19,27,43,15,15,15,17,22,16,17,36,43,51,55,45,47,17,22,38,18,32,34,50,50,20,45,38,46,38,42,...fields.map(()=>25)],2,start-1);
  wide("HWARANG WORKSPACE    /    조합 설계     ·     A열의 ‘선택’과 ‘제외’를 변경하세요.",1,32);
  wide(TERMS+(warn?"  ·  확인하지 못한 자료가 있습니다.":""),4);
  row(31);put(1,"선택 월보험료 합계",3,3);put(4,subtotal(selected(rows)).sum,6,1,"SUM(K"+start+":K"+last+")");
  for(const p of plans){
    row(29);put(1,(p.index+1)+"  ·  "+p.company,13+p.index%3,3);
    put(4,subtotal(selected(p.rows)).sum,7,1,"SUMIF(R"+start+":R"+last+","+(p.index+1)+",K"+start+":K"+last+")");
    put(5,p.product,16+p.index%3,8);
  }
  wide("원안의 월납 보험료를 합산합니다. 미가입 또는 주기와 금액이 불확실한 항목은 합산에서 제외합니다.");
  row();["반영","보험사","보장군","담보명","가입 (만원)","보험료 (원)","납입기간","보장기간","갱신 여부","납입주기","선택 월액 (원)","확인 사항","지급조건","상품명·버전","원본 위치","원본 담보명","원본 가입 / 보험료 / 갱신","상품 번호","비교 구분","표준 비교 항목","분류 근거","조건·원문 차이","원본 보험사","원본 상품명·버전","원본 지급조건","조건 대조","상위담보명","비교 묶음","항목별 비교","조건 요약","원문 비고",...fields.map(([,label])=>label)].forEach((t,i)=>put(i+1,t,1));
  for(const p of plans)for(const r of p.rows){
    const n=row(65),ok=eligible(r),choice=ok&&r.selected;
    put(1,ok?choice?"선택":"제외":"확인",ok?5:4);put(2,p.company,16+p.index%3);
    put(3,classify(r).group,3);put(4,r.name,11);put(5,num(r.amount)?r.amount/10000:r.amount,9);
    put(6,r.premium,7);put(7,r.pay);put(8,r.term);put(9,r.renew,r.renew===UNKNOWN?4:0);put(10,r.frequency||UNKNOWN);
    put(11,choice?r.premium:0,7,1,ok?'IF(A'+n+'="선택",F'+n+',0)':"");
    put(12,issues(r).join(" · ")||"인수조건 확인",2);put(13,r.condition,11);
    put(14,p.product,11);put(15,origin(r),2);put(16,r.original.name,11);
    put(17,[r.original.amount,r.original.premium,r.original.renew].join(" / "),2);put(18,p.index+1);
    const {g,c}=byRow.get(r);
    put(19,g.scopeText,3);put(20,g.name,11);put(21,classify(r).via);
    put(22,g.differences.join(" · "),g.different?4:2);
    put(23,r.original.company);put(24,r.original.product,11);put(25,r.original.condition,11);put(26,g.judgment,g.judgment==="동일 조건"?3:4);
    put(27,r.parent||"",11);put(28,g.section,3);put(29,c.strengths.join(" · "),3);put(30,c.evidence,11);
    put(31,r.notes??r.condition,11);
    fields.forEach(([key],i)=>put(32+i,r.facts?.[key]||"",11));
  }
  extras.push('<dataValidations count="1"><dataValidation type="list" showErrorMessage="1" sqref="A'+start+':A'+last+'"><formula1>"선택,제외"</formula1></dataValidation></dataValidations>');
  return done();
}
export async function xlsx(model,Zip,warn=false) {
  const z=new Zip(),names=["전체 특약 비교","환산 보험료 비교","조합 설계"];
  const doc=(path,body)=>z.file(path,'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+body);
  const relations=arr=>'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+arr.map(([type,to],i)=>'<Relationship Id="rId'+(i+1)+'" Type="'+rel+'/'+type+'" Target="'+to+'"/>').join("")+'</Relationships>';
  doc("[Content_Types].xml",'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'+[["workbook","sheet.main"],["styles","styles"],...names.map((_,i)=>["worksheets/sheet"+(i+1),"worksheet"])].map(([path,type])=>'<Override PartName="/xl/'+path+'.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.'+type+'+xml"/>').join("")+'</Types>');
  doc("_rels/.rels",relations([["officeDocument","xl/workbook.xml"]]));
  doc("xl/workbook.xml",'<workbook xmlns="'+ns+'" xmlns:r="'+rel+'"><sheets>'+names.map((n,i)=>'<sheet name="'+n+'" sheetId="'+(i+1)+'" r:id="rId'+(i+1)+'"/>').join("")+'</sheets><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>');
  doc("xl/_rels/workbook.xml.rels",relations([...names.map((_,i)=>["worksheet","worksheets/sheet"+(i+1)+".xml"]),["styles","styles.xml"]]));
  doc("xl/styles.xml",styles());
  doc("xl/worksheets/sheet1.xml",matrix(model,false,warn));
  doc("xl/worksheets/sheet2.xml",matrix(model,true,warn));
  doc("xl/worksheets/sheet3.xml",combinations(model,warn));
  return z.generateAsync({type:"uint8array",compression:"DEFLATE"});
}
