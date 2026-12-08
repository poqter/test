const {chromium}=require(process.env.SILSON_PLAYWRIGHT||"playwright");
const assert=require("node:assert/strict"),path=require("node:path");

(async()=>{
  const browser=await chromium.launch({executablePath:process.env.SILSON_CHROME||undefined,headless:true,args:["--no-sandbox"]});
  try {
    const root=process.env.SILSON_URL||"http://127.0.0.1:8765";
    const file=path.join(process.env.SILSON_FIXTURES||"/tmp","NOUPLOAD-FOUR-SCAN.pdf");
    let desktopSummary;
    for(const mobile of [false,true]){
      const page=await browser.newPage({viewport:{width:mobile?390:1200,height:900},hasTouch:mobile,isMobile:mobile});
      await page.addInitScript(()=>{
        Object.defineProperty(navigator,"hardwareConcurrency",{value:8});
        Object.defineProperty(navigator,"deviceMemory",{value:8});
      });
      const workers=[],outbound=[],errors=[];
      page.on("worker",w=>{if(new URL(w.url()).pathname.endsWith("/vendor/worker.min.js"))workers.push(w);});
      page.on("request",r=>{if(r.method()!=="GET"||!r.url().startsWith(root+"/"))outbound.push(r.url());});
      page.on("pageerror",e=>errors.push(e.message));
      await page.goto(root);
      const frame=page.frameLocator('iframe[title*="hwarang_silson_local"]');
      await frame.getByRole("button",{name:"4세대",exact:true}).click();
      await frame.locator("#receipt").setInputFiles(file);
      await frame.getByText("읽기 완료 · 확인한 페이지 4쪽",{exact:true}).waitFor({state:"attached",timeout:90000});
      assert.equal(await frame.locator("#pdf-progress").getAttribute("hidden"),null);
      const target=frame.locator("#pdf-total");
      assert.match(await target.textContent(),/동일 페이지 3쪽 제외/);
      assert.match(await target.textContent(),/금액을 읽은 영수증 1쪽/);
      assert.equal(workers.length,mobile?1:4);
      const summary=await target.textContent();
      if(mobile)assert.equal(summary,desktopSummary);
      else desktopSummary=summary;
      assert.deepEqual(outbound,[]);
      assert.deepEqual(errors,[]);
      await page.close();
    }
    console.log("4 desktop / 1 mobile OCR workers; identical rollup, duplicates excluded and no outbound uploads.");
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
