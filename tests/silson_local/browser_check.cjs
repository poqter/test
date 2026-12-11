const {chromium}=require(process.env.SILSON_PLAYWRIGHT || "playwright");
const assert=require("node:assert/strict");
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.SILSON_CHROME || undefined,headless:true,args:["--no-sandbox"]});
 try {
 const page=await browser.newPage({viewport:{width:390,height:920},isMobile:true,deviceScaleFactor:1,hasTouch:true});
 const root=process.env.SILSON_URL || "http://127.0.0.1:8765";
 const uploaded=[],outsider=[],sending=[],assets=[],faults=[];
 page.on("request",r=>{if(!r.url().startsWith(root)&&!r.url().startsWith("blob:")&&!r.url().startsWith("data:")) outsider.push(r.url()); if (r.method()!=="GET"||r.postData())sending.push([r.method(),r.url()]); if(r.url().includes("vendor/")) assets.push(r.url());});
 page.on("websocket",ws=>ws.on("framesent", ({payload})=>uploaded.push(Buffer.from(payload))));
 page.on("pageerror",err=>faults.push(err.message));
 page.on("console",msg=>{if(msg.type()==="error")console.error(msg.text());});
 await page.addInitScript(()=>window.addEventListener("message",e=>{if(e.data?.isStreamlitMessage){window.receiptMsgs??=[];window.receiptMsgs.push(e.data);}}));
 await page.goto(root);
 const f=page.frameLocator('iframe[title*="hwarang_silson_local"]');
 await f.getByRole("heading",{name:"실손 예상금 계산기"}).waitFor();
 const pick=(name)=>f.getByRole("button",{name,exact:true}).click();
 const file=(name)=>f.locator("#receipt").setInputFiles(require("node:path").join(process.env.SILSON_FIXTURES || "/tmp",name));
 const has=async(selector,value,timeout=12000)=>f.locator(selector).getByText(value,{exact:false}).first().waitFor({timeout});
 await file("NOUPLOAD-A81.pdf");await f.locator("#pdf-manual").click();await pick("5세대"); await has("#estimate","5,000원");
 await has("#estimate","14,100원"); await f.locator("main").screenshot({path:process.env.SILSON_SCREENSHOT || "/tmp/실손_모바일_가상영수증.png"});
 console.log("native PDF mobile passed");
 await file("NOUPLOAD-MISSING-A81.pdf");await f.locator("#pdf-manual").click();await has("#missing","공단부담금");
 await f.locator("#missing [data-field=fund]").fill("25000");await f.locator("#missing [data-field=fund]").press("Tab");await has("#estimate","5,000원");
 await f.locator("#detail summary").click();await pick("항목 직접 추가");await f.locator("#rows input").nth(0).fill("가상 비급여");await f.locator("#rows input").nth(1).fill("4100");await f.locator("#rows input").nth(1).press("Tab");await f.locator("#detail-agreed").check();await has("#estimate","4,100원");
 console.log("missing field and conservative scenario passed");
 for(const scan of ["NOUPLOAD-A81.png", "NOUPLOAD-SCAN-A81.pdf"]){
   await file(scan);
   if(scan.endsWith(".pdf"))await f.locator("#pdf-manual").click();
   await has("#read-status","스캔 인식 완료",40000);
   await pick("스캔에서 읽은 금액 확인");await has("#estimate","5,000원");
   console.log(scan+" OCR passed");
 }
 await file("NOUPLOAD-BLANK-A81.png");await has("#read-status","금액을 읽지 못했습니다",40000);
 assert.equal(await f.locator("#estimate strong").count(),0);
 await pick("새 상담");assert.equal(await f.locator("#receipt").inputValue(),"");
 await has("#estimate","가입 세대를 선택");
 const inside=await page.evaluate(()=>window.receiptMsgs??[]);
 assert.ok(inside.length);
 assert.ok(inside.every(m=>["streamlit:componentReady","streamlit:setFrameHeight"].includes(m.type)));
 assert.equal(inside.find(m=>JSON.stringify(m).includes("NOUPLOAD")),undefined);
 assert.deepEqual(sending,[]);assert.deepEqual(outsider,[]);assert.deepEqual(faults,[]);
 assert.ok(assets.some(x=>x.includes("/kor.traineddata.gz"))&&assets.some(x=>x.includes("/eng.traineddata.gz"))&&assets.some(x=>x.includes(".wasm")));
 const secret=/NOUPLOAD|SYNTHETIC-SILSON-PAYLOAD|%PDF/;
 assert.ok(uploaded.every(x=>!secret.test(x.toString("utf8"))));
 console.log("No POST, off-origin requests, receipt component values, or synthetic markers in websocket frames.");
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
