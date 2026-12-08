import {test} from "node:test";
import assert from "node:assert/strict";
import {isItemized,itemizedPage,pairStatements,canUseItemizedEvidence} from "../../modules/consultation/silson_local/receipt_pair.mjs";
import {pageCandidate,summarizePdf} from "../../modules/consultation/silson_local/pdf_rollup.mjs";
const meta=["진료일자: 2026-06-10","요양기관명: 가상한결의원","영수증 번호: DEMO-A188","환자 성명: 가상인"];
const receipt=pageCandidate(["진료비 영수증",...meta,"진료 구분: 통원","기관종별: 의원","급여 본인부담금 15,000","공단부담금 25,000","급여 전액본인부담금 0","비급여 9,100"].join("\n"));
const rows=["진료비 세부산정내역",...meta,"코드  명칭  단가  횟수  일수  총액  본인부담금  공단부담금  전액본인부담금  비급여",
"AC001  진찰료  40,000  1  1  40,000  15,000  25,000  0  0",
"BC002  치료상담  7,100  1  1  7,100  0  0  0  7,100",
"DC003  제증명료  2,000  1  1  2,000  0  0  0  2,000",
"합계  15,000  25,000  0  9,100"];
const detail=itemizedPage(rows.join("\n"));
test("match same visit, four amount columns and matching identifiers; count detail as evidence, not spending",()=>{
 assert.ok(isItemized(rows.join("\n")));
 const p=pairStatements([detail,receipt]);
 assert.equal(p.paired.get(1),detail);
 assert.equal(detail.statement.rows.find(r=>r.code==="DC003").excluded,true);
 assert.equal(detail.statement.rows.find(r=>r.code==="BC002").excluded,false);
 const base=summarizePdf(1,[detail,receipt]);
 assert.deepEqual([base.included,base.paid,base.payout],[1,24100,5000]);
 const verified=summarizePdf(1,[detail,receipt],{eligibleByPage:new Map([[1,7100]])});
 assert.deepEqual([verified.included,verified.paid,verified.payout],[1,24100,12100]);
});
test("reject ambiguous visits, wrong date, identifier or subtotal, and unsupported column layout",()=>{
 for(const [from,to] of [["DEMO-A188","DEMO-Z188"],["가상인","다른인"],["2026-06-10","2026-06-11"],["9,100","9,101"],["비급여","급여대상"]]){
  const wrong=itemizedPage(rows.join("\n").replace(from,to));
  assert.equal(pairStatements([receipt,wrong]).paired.size,0);
 }
 const withoutKey=itemizedPage(rows.filter(l=>!/영수증 번호|환자 성명/.test(l)).join("\n"));
 assert.equal(pairStatements([receipt,withoutKey]).paired.size,0);
 assert.equal(pairStatements([receipt,detail,detail]).paired.size,0);
 assert.equal(pairStatements([receipt,detail,receipt]).paired.size,0);
});

test("full itemized OCR cannot add evidence without uniquely matchable receipt information",()=>{
 assert.equal(canUseItemizedEvidence([receipt]),true);
 assert.equal(canUseItemizedEvidence([detail]),false);
 assert.equal(canUseItemizedEvidence([receipt,receipt]),false);
 assert.equal(canUseItemizedEvidence([{...receipt,key:{}}]),false);
 assert.equal(canUseItemizedEvidence([{...receipt,values:{...receipt.values,fund:""}}]),false);
 assert.equal(canUseItemizedEvidence([{...receipt,identity:null}]),false);
});
