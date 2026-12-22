// Minimal ECMA-376 package, generated locally. Text cells can never become formulas.
(function(G){
'use strict';
const H=G.HWContract,utf=new TextEncoder();
const table=Uint32Array.from({length:256},(_,a)=>{for(let i=0;i<8;i++)a=(a&1)?(0xedb88320^(a>>>1)):(a>>>1);return a>>>0});
function crc(data){let n=0xffffffff;for(const b of data)n=table[(n^b)&255]^(n>>>8);return (n^0xffffffff)>>>0}
function zip(files){
 const body=[],head=[];let offset=0,total=0;
 const pack=(...args)=>{const arr=[];for(let i=0;i<args.length;i+=2){let v=args[i+1];for(let n=args[i];n>0;n--){arr.push(v&255);v>>>=8}}return Uint8Array.from(arr)};
 for(const [name,str] of Object.entries(files)){
  const tag=utf.encode(name),data=utf.encode(str),size=data.length;
  const common=pack(2,20,2,0x800,2,0,2,0,2,0x21,4,crc(data),4,size,4,size,2,tag.length,2,0);
  body.push(pack(4,0x04034b50),common,tag,data);
  head.push(pack(4,0x02014b50,2,20),common,pack(2,0,2,0,2,0,4,0,4,offset),tag);
  offset+=30+tag.length+size;total+=46+tag.length;
 }
 const count=Object.keys(files).length;
 return new Blob([...body,...head,pack(4,0x06054b50,2,0,2,0,2,count,2,count,4,total,4,offset,2,0)],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'});
}
function xml(x){return String(x).slice(0,32767).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffe\uffff]/g,'').replace(/_x[\da-f]{4}_/gi,m=>'_x005F_'+m.slice(1)).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')}
const pre='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
const rel='http://schemas.openxmlformats.org/officeDocument/2006/relationships',ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main';
function rels(list){return pre+'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+list.map(([kind,path],i)=>'<Relationship Id="rId'+(i+1)+'" Type="'+rel+'/'+kind+'" Target="'+path+'"/>').join('')+'</Relationships>'}
const widths=[18,11.5,20,14,10,37,19,15,15,16,11,9,14,14,32,16];
const styles=pre+'<styleSheet xmlns="'+ns+'"><numFmts count="1"><numFmt numFmtId="164" formatCode="yyyy&quot;.&quot;mm&quot;.&quot;dd"/></numFmts><fonts count="3">'+[0,1,2].map(i=>'<font>'+(i?'<b/>':'')+'<sz val="'+(i===2?11:10)+'"/><name val="맑은 고딕"/><family val="2"/></font>').join('')+'</fonts><fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFF3F5F7"/><bgColor indexed="64"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFFFE7A6"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="3"><border><left/><right/><top/><bottom/><diagonal/></border>'+[1,2].map(i=>'<border><left style="thin"><color rgb="FFD1D6DB"/></left><right style="thin"><color rgb="FFD1D6DB"/></right><top/><bottom style="'+(i===2?'thick':'medium')+'"><color rgb="'+(i===2?'FF40546A':'FF74869A')+'"/></bottom><diagonal/></border>').join('')+'</borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="17"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'+[[2,0,2],...[0,2,3].flatMap(fill=>[[0,49],[1,49],[0,164],[1,3],[0,1]].map(([font,fmt])=>[font,fmt,1,fill]))].map(([font,fmt,b,fill=0])=>'<xf numFmtId="'+fmt+'" fontId="'+font+'" fillId="'+fill+'" borderId="'+b+'" xfId="0" applyNumberFormat="1" applyAlignment="1" applyFont="1" applyBorder="1" applyFill="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>').join('')+'</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>';
function cell(i,r,value,uncertain){
 const ref='ABCDEFGHIJKLMNOP'[i]+r;
 const t=String(value??'');
 let n,style=r===1?1:([1,9,13].includes(i)?3:2);
 if(r>1&&[7,8].includes(i)&&H.isDay(t)){
  const [y,m,d]=t.split('.').map(Number);
  n=Date.UTC(y,m-1,d)/86400000+25569;if(n<61)n--;style=4;
 }else if(r>1&&i===9&&H.valid('J',t)&&t.replace(/,/g,'').length<=14){n=Number(t.replace(/,/g,''));style=5}
 else if(r>1&&i===11&&H.valid('L',t)){n=Number(t);style=6}
 if(r>1&&uncertain)style+=10;
 else if(r>=3&&r%2===1)style+=5;
 if(n!==undefined)return '<c r="'+ref+'" s="'+style+'" t="n"><v>'+n+'</v></c>';
 return '<c r="'+ref+'" s="'+style+'" t="inlineStr"><is><t xml:space="preserve">'+xml(t)+'</t></is></c>';
}
function makeBook(items,flags=[]){
 if(items.length===0||items.some(a=>!Array.isArray(a)||a.length!==16))throw Error('저장할 16개 항목을 확인하세요.');
 const rows=[H.fields,...items],range='A1:P'+rows.length;
 const records=rows.map((r,i)=>{
  const lineCount=Math.max(...r.map((str,j)=>Math.ceil([...String(str)].reduce((n,ch)=>n+(ch.charCodeAt(0)>255?2:1),2)/(widths[j]*.87))));
  let height=i===0?29:Math.min(390,Math.max(45,16*lineCount+6));
  return '<row r="'+(i+1)+'" ht="'+height+'" customHeight="1">'+r.map((v,j)=>cell(j,i+1,v,flags[i-1]?.includes(j))).join('')+'</row>'
 }).join('');
 const sheet=pre+'<worksheet xmlns="'+ns+'"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><dimension ref="'+range+'"/><sheetViews><sheetView workbookViewId="0" showGridLines="0"><pane xSplit="2" ySplit="1" topLeftCell="C2" activePane="bottomRight" state="frozen"/><selection pane="topRight" activeCell="C1" sqref="C1"/><selection pane="bottomLeft" activeCell="A2" sqref="A2"/><selection pane="bottomRight" activeCell="C2" sqref="C2"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/><cols>'+widths.map((w,i)=>'<col min="'+(i+1)+'" max="'+(i+1)+'" width="'+w+'" customWidth="1"/>').join('')+'</cols><sheetData>'+records+'</sheetData><autoFilter ref="'+range+'"/><printOptions horizontalCentered="1"/><pageMargins left="0.25" right="0.25" top="0.3" bottom="0.3" header="0.15" footer="0.15"/><pageSetup orientation="landscape" paperSize="9" fitToWidth="1" fitToHeight="0"/></worksheet>';
 const main=pre+'<workbook xmlns="'+ns+'" xmlns:r="'+rel+'"><bookViews><workbookView activeTab="0"/></bookViews><sheets><sheet name="보유계약" sheetId="1" r:id="rId1"/></sheets><definedNames><definedName name="_xlnm.Print_Titles" localSheetId="0">\'보유계약\'!$1:$1</definedName></definedNames></workbook>';
 const types=pre+'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'+[['workbook','sheet.main'],['styles','styles'],['worksheets/sheet1','worksheet']].map(([name,kind])=>'<Override PartName="/xl/'+name+'.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.'+kind+'+xml"/>').join('')+'</Types>';
 return zip({'[Content_Types].xml':types,'_rels/.rels':rels([['officeDocument','xl/workbook.xml']]),'xl/workbook.xml':main,'xl/_rels/workbook.xml.rels':rels([['worksheet','worksheets/sheet1.xml'],['styles','styles.xml']]),'xl/styles.xml':styles,'xl/worksheets/sheet1.xml':sheet});
}
H.makeBook=makeBook;
})(globalThis);
