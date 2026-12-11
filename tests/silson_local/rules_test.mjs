import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {amount, extractReceipt, extractDetails, estimate} from "../../modules/consultation/silson_local/rules.mjs";
const data=JSON.parse(readFileSync(0,"utf8"));
for(const [args,want] of data) assert.equal(estimate(...args),want,JSON.stringify(args));
assert.equal(estimate(4,"통원","의원",15000,25000,0,100000,0),5000);
assert.equal(estimate(4,"통원","의원",25000,15000,0,100000,0),9375);
assert.equal(estimate(4,"통원","의원",15000,null,0,100000,0),null);
for(const bad of ["","1,,000","1,00","1.25","-1","1000000001"]) assert.equal(amount(bad),null);
const valid=extractReceipt("진료 구분: 통원\n기관종별: 의원\n급여 본인부담금 15,000\n공단부담금 25,000\n급여 전액본인부담금 0\n비급여 4,100");
assert.deepEqual(valid,{covered:15000,fund:25000,full:0,private:4100,visit:"통원",hospital:"의원"});
assert.equal(extractReceipt("급여 본인부담금 15,000\n급여 본인부담금 18,000").covered,null);
assert.equal(extractReceipt("급여 본인부담금 15,000").fund,null);
const header="급여   비급여\n본인부담금   공단부담금   전액본인부담";
assert.equal(extractReceipt(header+"\n합계 15,000 25,000 0 4,100").private,4100);
assert.equal(extractReceipt(header+"\n합계 44,100 15,000 25,000 0 4,100").fund,25000);
assert.equal(extractReceipt(header+"\n합계 44,200 15,000 25,000 0 4,100").fund,null);
assert.equal(extractReceipt(header+"\n합계 15,000 25,000 0 4,100\n합계 15,900 25,000 0 4,100").covered,null);
assert.deepEqual(extractDetails("A123  제증명료  10,000\nX321  치료재료  4,100\n합계  14,100").map(r=>r.classification),["exclude","pending"]);

const {totalValues}=await import("../../modules/consultation/silson_local/scan.mjs");
function tsv(items){
 return "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"+
   items.map(([x,y,s,conf=94])=>[5,1,1,1,1,1,x,y,25,15,conf,s].join("\t")).join("\n");
}
const form=tsv([[10,63,"합계"],[200,65,"15,000"],[360,63,"25,000"],[530,65,"4,100"]]);
const gross=tsv([[30,12,"진료비"],[310,20,"44,100"]]);
assert.deepEqual(totalValues(form,gross,3),[15000,25000,4100,0]);
assert.equal(totalValues(form,tsv([[30,12,"진료비"],[310,20,"44,101"]]),3),null);
assert.equal(totalValues(form,tsv([[310,20,"44,100"]]),3),null);
assert.equal(totalValues(tsv([[10,63,"합계"],[200,65,"15,000"],[360,63,"25,000",40],[530,65,"4,100"]]),gross,3),null);

const {estimateVisit, missingForVisit, summarizeVisits} = await import("../../modules/consultation/silson_local/visits.mjs");
const visitAmounts = {visit:"통원",hospital:"의원",covered:"15000",fund:"25000",full:"0",private:"0",rx:false,rxp:"",rxf:"",cap:"",deductible:""};
const visitA={values:visitAmounts,eligible:0}, visitB={values:{...visitAmounts},eligible:0};
const two=summarizeVisits(3,[visitA,visitB]);
assert.equal(two.payout,10000); // deduct 10,000 twice, not once from a 30,000 total
assert.equal(two.paid,30000);
assert.equal(two.count,2);
assert.equal(summarizeVisits(3,[visitA,visitB],7000).payout,7000);
const unknown={values:{...visitAmounts,covered:"x"},eligible:0};
assert.equal(summarizeVisits(3,[visitA,unknown]).count,1);
assert.equal(summarizeVisits(3,[visitA,unknown]).paid,15000);
const pharma={...visitAmounts,rx:true,rxp:"5000",rxf:"5000"};
assert.equal(estimateVisit(3,pharma).payout,10000); // same prescription joined before the visit deduction
assert.ok(missingForVisit(4,{...visitAmounts,fund:""}).includes("fund"));

const {pageCandidate,summarizePdf}=await import("../../modules/consultation/silson_local/pdf_rollup.mjs");
const autoFixture=(date,covered="15,000")=>pageCandidate("진료비 영수증\n진료일자: "+date+
 "\n요양기관명: 가상한결의원\n진료 구분: 통원\n기관종별: 의원\n급여 본인부담금 "+covered+
 "\n공단부담금 25,000\n급여 전액본인부담금 0\n비급여 0");
const t1=autoFixture("2026-05-02"), t2=autoFixture("2026-05-05","22,000");
assert.equal(summarizePdf(3,[t1,t2]).payout,17000);
assert.equal(summarizePdf(3,[t1,t2,{kind:"duplicate"},{kind:"unread"}]).payout,17000);
assert.equal(summarizePdf(3,[t1,t2,{...t1}]).included,1); // two candidates may be one visit
assert.equal(summarizePdf(3,[{...t1,identity:null},t2]).needsDistinct,1);
assert.equal(summarizePdf(3,[{...t1,scanned:true}]).needsScan,1);
assert.equal(summarizePdf(3,[{...t1,identity:null,scanned:true}],{confirmDistinct:true,confirmScan:true}).payout,5000);
assert.equal(pageCandidate("진료비 세부산정내역\n"+"급여 본인부담금 15,000").kind,"nonreceipt");
assert.equal(pageCandidate("진료비 영수증\n급여 본인부담금 15,000").kind,"unread");
const quote=pageCandidate("진료비 예상 견적서\n진료일자: 2026-05-02\n요양기관명: 가상한결의원\n진료 구분: 통원\n기관종별: 의원\n급여 본인부담금 50,000\n공단부담금 50,000\n급여 전액본인부담금 0\n비급여 0");
assert.equal(quote.kind,"unread");
assert.equal(summarizePdf(3,[t1,quote]).included,1);
const amounts="급여 본인부담금 15,000\n공단부담금 25,000\n급여 전액본인부담금 0\n비급여 4,100";
assert.equal(extractReceipt(amounts+"\n환자부담총액 19,100").conflict,undefined);
assert.match(extractReceipt(amounts+"\n환자부담총액 18,100").conflict,/차이 1000원/);
assert.match(extractReceipt(amounts+"\n환자부담총액 19,1OO").conflict,/판독/);
