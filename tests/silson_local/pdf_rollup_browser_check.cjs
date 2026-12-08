const {chromium}=require(process.env.SILSON_PLAYWRIGHT||"playwright");
const assert=require("node:assert/strict"),path=require("node:path"),fs=require("node:fs");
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
 const font=await f.locator("h1").evaluate(async el=>{
  const faces=await document.fonts.load('700 16px "HW LINE Seed"','실손');
  return faces.length>0&&faces.every(face=>face.status==="loaded")&&getComputedStyle(el).fontFamily.includes("HW LINE Seed");
 });
 assert.equal(font,true);
 const entry=await f.locator(".entry").boundingBox(), result=await f.locator(".result").boundingBox();
 if(width===390)assert.ok(result.y>entry.y+entry.height-2);else assert.ok(result.x>entry.x+entry.width);
 await f.locator("#open-edit").click();
 assert.equal(await f.locator("#edit").getAttribute("open"),"");
 await f.getByRole("button",{name:"4세대",exact:true}).click();
 const valid=path.join(process.env.SILSON_FIXTURES||"/tmp","NOUPLOAD-ROLLUP-R29.pdf");
 const drop=f.locator("#receipt-drop");
 const dragFile=async (base64,name,type)=>drop.evaluate((el,{base64,name,type})=>{
  const bytes=Uint8Array.from(atob(base64),c=>c.charCodeAt(0));
  const dataTransfer=new DataTransfer();
  dataTransfer.items.add(new File([bytes],name,{type}));
  const trigger=(target,event)=>!target.dispatchEvent(new DragEvent(event,{dataTransfer,bubbles:true,cancelable:true}));
  const enter=trigger(el,"dragenter");
  const active=el.classList.contains("is-dragging");
  const over=trigger(el.querySelector("span"),"dragover");
  const placed=trigger(el.querySelector("span"),"drop");
  return {enter,active,over,placed,cleared:!el.classList.contains("is-dragging")};
 },{base64,name,type});
 if(width===390)await f.locator("#receipt").setInputFiles(valid);
 else assert.deepEqual(await dragFile(fs.readFileSync(valid).toString("base64"),path.basename(valid),"application/pdf"),
   {enter:true,active:true,over:true,placed:true,cleared:true});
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
 if(width!==390){
  await dragFile("eA==","unsupported.txt","text/plain");
  assert.equal(await f.locator("#drop-status").innerText(),"PDF, PNG, JPG 파일만 첨부할 수 있어요.");
  assert.equal(await target.locator(".metric.payout strong").innerText(),"17,000원");
  assert.equal(await f.locator("#receipt").evaluate(el=>el.files.length),1);
 }
 await f.getByRole("button",{name:"새 상담",exact:true}).click();
 assert.equal(await f.locator("#pdf-rollup").isVisible(),false);
 // A damaged PDF must not switch healthy siblings back to the manual queue.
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
 console.log("Workspace font, desktop PDF drop, mobile picker, 5-page PDF auto scan, two independent deductions, partial total, duplicate/detail exclusion, reset and privacy boundary passed.");
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
