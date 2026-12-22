// Synthetic pixels and OCR responses only. The private reader is not a CI asset.
const assert = require('node:assert/strict');
const test = require('node:test');
const mask = '010-0000-****', first = '010-0000-1234', second = '010-0000-5678';
const legacy = {state:'masked'};
const phone = {
  prefix: t => t === mask ? '010-0000-' : '',
  full: t => /^010-\d{4}-\d{4}$/.test(t) ? t : '',
  vicinity: d => [0, 0, d.w, d.h],
  notice: {ambiguous:'multiple', uncertain:'uncertain', different:'different'},
  inspect: d => d.other || legacy, scan: d => d.other || legacy,
  resolve(base, [hit]) {
    assert.equal(base, mask);
    assert.equal(hit.n, 2);
    if (!hit.number.startsWith(phone.prefix(base))) return {state:'different'};
    return hit.q < 73 ? {state:'uncertain'} : {...hit, state:'matched'};
  },
};
globalThis.HWContract = {
  phone, marks: () => ({n:4}),
  crop(d, box) {
    const [x,y,r,b] = box, w = r-x, h = b-y;
    const a = [], xs = [], ys = [];
    for (let j=0; j<h; j++) for (let i=0; i<w; i++) {
      const v = d.gray[(j+y)*d.w+i+x];
      a.push(v);
      if (v < 156) { xs.push(i); ys.push(j); }
    }
    return {a,w,h,box,blank:!xs.length,l:Math.min(...xs),r:Math.max(...xs),u:Math.min(...ys),v:Math.max(...ys)};
  }
};
require('../modules/consultation/contracts_v13/phone_tooltips.js');

function screen(scale=1) {
  const p = n => Math.round(n*scale);
  const w = p(500), h = p(220), gray = new Uint8Array(w*h).fill(255);
  const header = {A:[180,78,282,96].map(p)};
  for (const k of ['C','D','F','O']) header[k] = [0,0,1,1];
  const d = {w,h,gray,header,s:scale};
  const head = {A:{value:mask, reasons:[]},F:{value:'', reasons:[]}};
  function rect(x,y,width,height,color) {
    for (let row=y; row<y+height; row++) gray.fill(color,row*w+x,row*w+x+width);
  }
  function draw(x,y) {
    const edge = Math.max(1,p(1)), l=p(x), t=p(y), width=p(106), height=p(26);
    rect(l,t,width,height,85);
    rect(l+edge,t+edge,width-2*edge,height-2*edge,255);
    rect(l+width-1,t+edge,1,height-2*edge,185);
    for (let i=0; i<11; i++) rect(l+p(8+i*8),t+p(8),p(7),p(10),115);
  }
  const check = (a=first,b=first,confidence=90) => phone.inspect(d, head, (c,lang,mag,mode) => {
    assert.equal(lang,'eng');
    if (c.box[1] === header.A[1]) return {t:'?',q:10};
    if (c.box[1] === header.A[1]+1) return {t:mask,q:90};
    assert.equal(mode,1);
    return {t:mag===3?a:b,q:mag===3?confidence:90};
  });
  return {head,d,draw,rect,check};
}

test('follow moving light panels at different scales without reusing a number', () => {
  for (const scale of [.75,1,2]) for (const [x,y,n] of [[250,110,first],[142,33,second]]) {
    const s=screen(scale);
    s.draw(x,y);
    const result=s.check(n,n);
    assert.equal(result.state,'matched');
    assert.equal(s.head.A.value,n);
    assert.equal(result.base,mask);
    assert.ok(result.box[0] > result.panel[0]);
  }
  assert.equal(screen().check(),legacy);
});

test('trim focus border only with a confirmed visible mask', () => {
  for (const [value,expected] of [['?',first],['010-9999-?', '010-9999-?']]) {
    const s=screen();
    s.head.A.value=value;
    s.rect(180,78,102,1,50);
    s.draw(215,100);
    s.check();
    assert.equal(s.head.A.value,expected);
  }
});

test('read the light panel after a separator was counted as a fifth star', () => {
  const s=screen(.935);
  const initial=mask+'*';
  s.head.A.value=initial;
  s.draw(240,108);
  const reads=[];
  const result=phone.inspect(s.d,s.head,(cell,lang,mag)=>{
    const field=cell.box[1]===s.d.header.A[1];
    reads.push([field,mag]);
    return {t:field?mask:first,q:91};
  });
  assert.equal(result.state,'matched');
  assert.equal(result.base,mask);
  assert.equal(s.head.A.value,first);
  assert.deepEqual(reads,[[true,4],[true,3],[false,3],[false,4]]);
});

test('do not convert extra marks into digits without checking both regions', () => {
  const wrong='010-1111-****';
  for (const [initial,a,b,q,tooltip,expected] of [
    [mask+'*',mask,wrong,91,first,mask+'*'],
    [wrong+'*',mask,mask,91,first,wrong+'*'],
    [mask+'*',mask,mask,30,first,mask+'*'],
    [mask+'*',mask,mask,undefined,first,mask+'*'],
    [mask+'*',mask,mask,91,null,mask],
    [mask+'*',mask,mask,91,'010-1111-1234',mask],
    [mask+'*',mask,mask,91,mask,mask],
  ]) {
    const s=screen();
    s.head.A.value=initial;
    if (tooltip) s.draw(215,100);
    const result=phone.inspect(s.d,s.head,(cell,lang,mag)=>
      cell.box[1]===s.d.header.A[1]?{t:mag===4?a:b,q}:{t:tooltip,q:91});
    assert.notEqual(result.state,'matched');
    assert.equal(s.head.A.value,expected);
  }
});

test('keep mask on disagreement, low confidence, truncation or a foreign prefix', () => {
  const other = '010-1111-1234';
  for (const args of [[first,second],[first,first,10],[first,mask],[mask,mask],[other,other]]) {
    const s=screen();
    s.draw(250,110);
    assert.notEqual(s.check(...args).state,'matched');
    assert.equal(s.head.A.value,mask);
  }
});

test('do not silently choose between panels or other matching numbers', () => {
  for (const anotherPanel of [true,false]) {
    const s=screen();
    s.draw(250,110);
    if (anotherPanel) s.draw(125,110);
    else s.d.other={state:'matched',number:second};
    assert.equal(s.check().state,'ambiguous');
    assert.equal(s.head.A.value,mask);
  }
});

test('keep a complete field and delegate dark, unboxed and out-of-selection reads', () => {
  const s=screen();
  s.d.other={state:'matched',number:second};
  assert.equal(s.check(),s.d.other);
  s.draw(225,110);
  s.head.A.value=first;
  s.check();
  assert.equal(s.head.A.value,first);
  assert.equal(phone.scan(s.d,mask,assert.fail,[20,20,130,65]),s.d.other);
  assert.equal(phone.scan(s.d,mask,()=>({t:first,q:90}),[220,106,340,140]).number,first);
});

test('flag an overlapped address and remove only the matched phone from it', () => {
  const s=screen();
  s.draw(160,110);
  s.d.header.F=[0,110,175,140];
  s.head.F.value='예시로 123 '+first;
  s.check();
  assert.equal(s.head.F.value,'예시로 123');
  assert.equal(s.head.F.reasons.length,1);
});

test('one touching corner is allowed only with both walls intact', () => {
  const s=screen();
  s.draw(250,110);
  s.rect(356,135,4,1,80);
  assert.equal(s.check().state,'matched');
  const broken=screen();
  broken.draw(250,110);
  broken.rect(356,135,4,1,80);
  broken.rect(355,111,1,24,255);
  assert.notEqual(broken.check().state,'matched');
});
