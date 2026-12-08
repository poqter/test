const {chromium}=require(process.env.SILSON_PLAYWRIGHT||"playwright");
const assert=require("node:assert/strict"),path=require("node:path");
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.SILSON_CHROME||undefined,headless:true,args:["--no-sandbox"]});
 try{
 const root=process.env.SILSON_URL||"http://127.0.0.1:8765";
 for(const width of [390,1100]){
 const p=await browser.newPage({viewport:{width,height:900},isMobile:width===390});
 const posts=[],outside=[],frames=[],errors=[];
 p.on("request",r=>{if(r.method()!=="GET")posts.push(r.url());if(!r.url().startsWith(root)&&!r.url().startsWith("data:")&&!r.url().startsWith("blob:"))outside.push(r.url());});
 p.on("websocket",w=>w.on("framesent",e=>frames.push(Buffer.from(e.payload).toString("utf8"))));
 p.on("pageerror",err=>errors.push(err.message));
 await p.goto(root);
 const f=p.frameLocator('iframe[title*="hwarang_silson_local"]');
 await f.locator("#open-edit").waitFor({state:"visible"});
 const entry=await f.locator(".entry").boundingBox(), result=await f.locator(".result").boundingBox();
 if(width===390)assert.ok(result.y>entry.y+entry.height-2);else assert.ok(result.x>entry.x+entry.width);
 await f.locator("#open-edit").click();
 assert.equal(await f.locator("#edit").getAttribute("open"),"");
 await f.getByRole("button",{name:"4세대",exact:true}).click();
 await f.locator("#receipt").setInputFiles(path.join(process.env.SILSON_FIXTURES||"/tmp","NOUPLOAD-ROLLUP-R29.pdf"));
 await f.getByText("읽기 완료 · 확인한 페이지 5쪽").waitFor({timeout:30000});
 const target=f.locator("#pdf-total");
 for(const s of ["17,000원","24,100원","41,100원","부분 합계","확인 필요 1쪽","동일 페이지 1쪽","영수증이 아닌 문서 1쪽"])
  await target.getByText(s,{exact:false}).first().waitFor({timeout:5000});
 const partial=target.locator(".summary-state.partial");
 assert.equal(await partial.innerText(),"4세대 · 부분 합계 · 2건 반영 · 확인 필요 1쪽");
 assert.equal(await target.locator(".raw-spend").getAttribute("open"),null);
 assert.equal(await target.locator(".metric.payout strong").innerText(),"17,000원");
 assert.equal(await f.locator("#open-edit").isVisible(),false);
 assert.equal(await f.locator("#receipt-options select").count(),0);
 assert.equal(await f.locator("#visits").isVisible(),false);
 await f.getByRole("button",{name:"새 상담",exact:true}).click();
 assert.equal(await f.locator("#pdf-rollup").isVisible(),false);
 // A damaged PDF must not switch healthy siblings back to the manual queue.
 const valid=path.join(process.env.SILSON_FIXTURES||"/tmp","NOUPLOAD-ROLLUP-R29.pdf");
 const damaged={name:"NOUPLOAD-BROKEN-R30.pdf",mimeType:"application/pdf",buffer:Buffer.from("%PDF-1.4\nnot a valid PDF")};
 for(const files of [[damaged,valid],[valid,damaged]]){
  await f.getByRole("button",{name:"4세대",exact:true}).click();
  await f.locator("#receipt").setInputFiles(files.map(file=>typeof file==="string"?{name:path.basename(file),mimeType:"application/pdf",buffer:require("node:fs").readFileSync(file)}:file));
  await f.getByText("읽기 완료 · 확인한 페이지 5쪽").waitFor({timeout:30000});
  await target.getByText("열지 못한 파일 1개",{exact:false}).first().waitFor();
  await target.getByText("17,000원",{exact:false}).first().waitFor();
  assert.equal(await f.locator("#receipt-options select").count(),0);
  await f.getByRole("button",{name:"새 상담",exact:true}).click();
 }
 assert.deepEqual(posts,[]);assert.deepEqual(outside,[]);assert.deepEqual(errors,[]);
 assert.ok(frames.every(f=>!/NOUPLOAD|가상한결|24,100|%PDF/.test(f)));
 await p.close();
 }
 console.log("5-page single PDF auto scan, two independent deductions, partial total, duplicate/detail exclusion, reset and privacy boundary passed.");
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
