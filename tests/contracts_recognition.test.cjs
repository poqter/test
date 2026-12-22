// No live gate or customer data. Exercise the worker adapter with synthetic glyphs.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const text=(t,q=93)=>({t,q});
const keys=['client','A','C','D','F','O','B','E','G','P'];
function fakeCell(box,ink){
  const a=new Uint8Array(384).fill(ink);
  for(let y=0;y<16;y++)a[y*24+10]=255;
  return {w:24,h:16,l:1,r:20,u:2,v:13,s:1,box,a};
}
globalThis.HWContract={
  locate(){
    const cells=Object.fromEntries(keys.map((k,i)=>[k,[i*25,0,i*25+24,16]]));
    const {B,E,G,P,...header}=cells;
    return {header,records:[{B,E,G,P}],gray:new Uint8Array(64000).fill(255),w:320,
      xs:[0,260],ys:[165,191],s:1};
  },
  valid:(k,s)=>/^[가-힣]{2,12}$/.test(s),
  marks:()=>({n:4,start:14}),
  segment:(c,a,b)=>({...c,w:b-a}),
  extract(config,w,h,read){
    const grid=globalThis.HWContract.locate(),row={values:Array(16).fill(''),warnings:{}};
    function readAt(box,shade,initial){
      const c=fakeCell(box,shade);
      for(const [z,m] of [[4,0],[3,3],[3,1]])read(c,'kor',z,m);
      return initial;
    }
    const {B,E,G,P}=grid.records[0];
    readAt(grid.header.client,10);
    row.values[1]=readAt(B,30,'한영민');
    row.values[4]=readAt(E,100,config.insured);
    row.values[6]=readAt(G,130,config.product);
    row.values[15]=readAt(P,150,'80003');
    return {rows:[row]};
  }
};
const H=globalThis.HWContract;
require('../modules/consultation/contracts_v13/recognition.js');

function run({insured='한명민',product='가상건강',dispute=false,maskConflict=false,ink='한영민'}={}){
  const calls=[];
  const {rows:[row]}=H.extract({insured,product},320,200,(c,lang,z,m)=>{
    calls.push([c.a[0],lang,z,m]);
    if(c.a[0]===10||c.a[0]===30)return text('한영민');
    if(c.a[0]===100){
      if(!dispute)return text(insured);
      return text(m===1?ink:insured,90);
    }
    if(c.a[0]===130)return text(product);
    return text(maskConflict&&m===1?'80004':'80003');
  });
  return {row,calls};
}
test('do not copy a customer name into a different insured field',()=>{
  const {row,calls}=run();
  assert.equal(row.values[1],'한영민');
  assert.equal(row.values[4],'한명민');
  assert.equal(calls.filter(([shade])=>shade===100||shade===130).length,6);
});
test('a disputed initial needs local evidence, unrelated candidates stay flagged',()=>{
  assert.equal(run({dispute:true}).row.values[4],'한영민');
  const {row}=run({dispute:true,ink:'전가상'});
  assert.equal(row.values[4],'한명민');
  assert.ok(row.warnings[4]);
});
test('masked policy never grows digits, disagreement keeps only mask',()=>{
  assert.equal(run().row.values[15],'80003****');
  assert.equal(run({maskConflict:true}).row.values[15],'****');
});
test('English comparison never strips an existing version or fills clipped text',()=>{
  const {calls,row}=run({product:'가상CI(V2.0)'});
  assert.equal(row.values[6],'가상CI(V2.0)');
  for(const language of ['eng','kor+eng'])assert.ok(calls.some(([shade,lang])=>shade===130&&lang===language));
  const clipped=run({product:'가상CI(V…'}).row;
  assert.equal(clipped.values[6],'가상CI(V…');
  assert.ok(clipped.warnings[6]);
});
