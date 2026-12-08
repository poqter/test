import {test} from "node:test";
import assert from "node:assert/strict";
import {verifiedWideReceipt} from "../../modules/consultation/silson_local/rotated_receipt.mjs";
import {extractReceipt} from "../../modules/consultation/silson_local/rules.mjs";
const fixture=[
  ["합",20,40],["계",193,40],["15,000",500,40],["25,000",740,40],["3,000",1240,40],
  ["진료비",20,150],["총액",95,150],["43,000",340,155],
  ["외래",25,254],["진료비",155,254],["계산서",215,254],
];
const tsv=rows=>rows.map(([text,x,y,confidence=93],i)=>[5,1,1,1,1,i+1,x,y,12,18,confidence,text].join("\t")).join("\n");
const blank=[false,false,false,true,false];
test("receipt subtotals reconcile to gross; only proven blank subtotal becomes zero",()=>{
  const parsed=extractReceipt(verifiedWideReceipt(tsv(fixture),blank));
  assert.deepEqual(parsed,{covered:15000,fund:25000,full:0,private:3000,visit:"",hospital:""});
});
test("an unrecognized nonblank cell, label mismatch or amount mismatch fails closed",()=>{
  const errors=[
    fixture.map(x=>x[0]==="43,000"?["42,900",...x.slice(1)]:x),
    fixture.filter(x=>x[0]!=="합"),
    fixture.map(x=>x[0]==="계산서"?["세부산정내역",...x.slice(1)]:x),
    fixture.map(x=>x[0]==="15,000"?[...x,52]:x),
  ];
  for(const bad of errors)assert.equal(verifiedWideReceipt(tsv(bad),blank),"");
  assert.equal(verifiedWideReceipt(tsv(fixture),[false,false,false,false,false]),"");
});
test("strict OCR grouping, independent gross and ambiguous visit metadata",()=>{
  const amended=fixture.map(x=>x[0]==="25,000"?["25.000",...x.slice(1)]:x)
    .concat([["입원",65,254]]);
  const parsed=extractReceipt(verifiedWideReceipt(tsv(amended),blank));
  assert.equal(parsed.fund,25000);
  assert.equal(parsed.visit,"");
  assert.equal(verifiedWideReceipt(tsv(amended.map(x=>x[0]==="25.000"?["250.00",...x.slice(1)]:x)),blank),"");
});
