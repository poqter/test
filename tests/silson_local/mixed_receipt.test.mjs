import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mixedTextReceipt,mixedScanHeading,mixedReceiptCandidate,confirmMixedReceipt,compactScanValues,nativeReceiptVisit,mixedReceiptTitleRect,mixedScanHeadingRect,mixedScanHeadingBands} from '../../modules/consultation/silson_local/mixed_receipt.mjs';

test('explicit certificates and prescription headings are ancillary, not receipts', ()=>{
  assert.deepEqual(mixedScanHeading('진 단 서'),{kind:'nonreceipt',reason:'certificate'});
  assert.deepEqual(mixedScanHeading('처 방 전'),{kind:'nonreceipt',reason:'prescription'});
  assert.equal(mixedScanHeading('진료비계산서·영수증\n처방전이 있습니다').kind,'unknown');
});
test('itemized page never becomes a bill and totals require two reconciliations', ()=>{
  const detail = '진료비 세부산정내역\n계  1000  300  500  0  200\n끝수처리 조정금액  0  3  -3  0  0\n합 계  1000  303  497  0  200';
  assert.deepEqual(mixedTextReceipt(detail),{kind:'nonreceipt',reason:'itemized',amounts:[303,497,0,200]});
  assert.deepEqual(mixedTextReceipt(detail.replace('303  497','304  496')),{kind:'nonreceipt',reason:'itemized'});
  assert.equal(mixedTextReceipt('내용 미확인').kind,'unknown');
});
const tokens=(badBill=false) => {
  const items=[];
  const add=(text,x,y)=>{
    const str=String(text),width=str.length*.008*595;
    items.push({str,width,transform:[1,0,0,1,x*595-width,(1-y)*841]});
  };
  const columns=[.286,.419,.564,.709], amounts=[12345,45678,0,999];
  for(const y of [.166,.179,.193,.206,.570,.583])
    for(const x of columns)add(0,x,y);
  columns.forEach((x,i)=>add(amounts[i],x,.610));
  add(badBill?59023:59022,.966,.146);
  add(45678,.966,.173);
  add(13344,.966,.200);
  return items;
};
test('digit-only template requires independent totals, layout, and printed heading',()=>{
  const view=[0,0,595,841];
  const amounts=mixedReceiptCandidate(tokens(),view);
  assert.deepEqual(amounts,[12345,45678,0,999]);
  assert.equal(confirmMixedReceipt(amounts,'납부확인서').kind,'unknown');
  assert.equal(confirmMixedReceipt(amounts,'진 료 비 계 산 서 · 영 수 증').kind,'receipt');
  assert.equal(confirmMixedReceipt(amounts,'진료비계산서ㆍ영수증').kind,'receipt');
  assert.equal(mixedReceiptCandidate(tokens(true),view),null);
  assert.equal(mixedReceiptCandidate(tokens().slice(1),view),null);
});
function montage(label,values){
  return ['header', ...[label,...values].flatMap((value,i)=>value == null?[] : [
    [5,1,1,1,1,1,10+(i%3)*175,10+Math.floor(i/3)*90,50,22,90,String(value)].join('\t')
  ])].join('\n');
}
test('scanned amounts and an empty printed cell require matched gross and patient total',()=>{
  assert.deepEqual(compactScanValues(montage('합계',[2300,5800,null,1234,9334,3500])),[2300,5800,0,1234]);
  assert.equal(compactScanValues(montage('합계',[2300,5800,null,1234,9335,3500])),null);
  assert.equal(compactScanValues(montage('합계',[2300,5800,null,1234,9334,3400])),null);
  assert.equal(compactScanValues(montage('총액',[2300,5800,null,1234,9334,3500])),null);
});

test('cover fallback dimensions and only explicit native visit headings',()=>{
  assert.equal(nativeReceiptVisit('외 래\n진료기록'), 'outpatient');
  assert.equal(nativeReceiptVisit('퇴 원\n진료기록'), 'inpatient');
  assert.equal(nativeReceiptVisit('외래 입원 퇴원\n진료기록'), null);
  for(const [x,y,x1,y1] of [mixedReceiptTitleRect,mixedScanHeadingRect,...mixedScanHeadingBands])
    assert.ok(x>=0 && y>=0 && x1<=1 && y1<=1 && x<x1 && y<y1);
});
test('only exactly labeled redundant gross may have slightly lower OCR confidence',()=>{
  const tokens=montage('합계',[2300,5800,null,1234,9334,3500]);
  const lowerGross=tokens.replace('\t90\t9334','\t52\t9334');
  assert.deepEqual(compactScanValues(lowerGross),[2300,5800,0,1234]);
  assert.equal(compactScanValues(lowerGross.replace('합계','합')),null);
  assert.equal(compactScanValues(lowerGross.replace('9334','9333')),null);
  assert.equal(compactScanValues(tokens.replace('\t90\t1234','\t52\t1234')),null);
});