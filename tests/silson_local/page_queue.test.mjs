import assert from "node:assert/strict";
import test from "node:test";
import { pdfPageConcurrency, readPagesInOrder } from "../../modules/consultation/silson_local/page_queue.mjs";

test("only a capable desktop uses 4 lanes; mobile and low memory remain sequential",()=>{
  assert.equal(pdfPageConcurrency({finePointer:true,cores:8,memory:8}),4);
  assert.equal(pdfPageConcurrency({finePointer:true,cores:6}),4);
  assert.equal(pdfPageConcurrency({finePointer:true,cores:4,memory:4}),2);
  assert.equal(pdfPageConcurrency({finePointer:true,cores:8,memory:2}),1);
  assert.equal(pdfPageConcurrency({finePointer:true,cores:8,mobile:true}),1);
  assert.equal(pdfPageConcurrency({finePointer:false,cores:12}),1);
  assert.equal(pdfPageConcurrency(),1);
});
const tick=()=>new Promise(resolve=>setImmediate(resolve));
test("4 active lanes preserve original page/duplicate order despite failures and early completions",async()=>{
  const releases=new Map(),busy=new Set(),received=[],settled=[];
  let peak=0;
  const done=readPagesInOrder([1,2,3,4,5,6],[0,1,2,3],()=>true,
    (page,lane)=>{
      assert.ok(!busy.has(lane));
      busy.add(lane);
      peak=Math.max(peak,busy.size);
      return new Promise((resolve,reject)=>releases.set(page,()=>page===4?reject(new Error()):resolve(page%2)))
        .finally(()=>busy.delete(lane));
    },(page,outcome)=>received.push([page,outcome]),page=>settled.push(page));
  await tick();
  assert.deepEqual([...releases.keys()],[1,2,3,4]);
  for(const i of [4,3,2])releases.get(i)();
  await tick();
  assert.deepEqual(received,[]);
  assert.equal(releases.size,6);
  assert.deepEqual(settled,[4,3,2]);
  releases.get(6)();releases.get(5)();
  await tick();
  assert.deepEqual(received,[]);
  releases.get(1)();
  await done;
  assert.equal(peak,4);
  assert.deepEqual(received,[[1,{value:1}],[2,{value:0}],[3,{value:1}],
    [4,{failed:true}],[5,{value:1}],[6,{value:0}]]);
});
test("reset suppresses old results and drains active renders before cleanup",async()=>{
  const releases=[],committed=[];
  let active=true,cleaned=false;
  const done=readPagesInOrder([1,2,3,4,5],[0,1,2,3],()=>active,
    page=>new Promise(resolve=>releases.push(()=>resolve(page))),page=>committed.push(page))
    .then(()=>{cleaned=true;});
  await tick();
  active=false;
  releases[0]();
  await tick();
  assert.equal(cleaned,false);
  releases.slice(1).forEach(release=>release());
  await done;
  assert.deepEqual(committed,[]);
  assert.equal(releases.length,4);
});
