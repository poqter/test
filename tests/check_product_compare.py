"""Actual Streamlit component, offline synthetic uploads and browser downloads."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import openpyxl
from playwright.sync_api import sync_playwright, expect
from pypdf import PdfReader
from product_compare_samples import samples, proposal, carrier_pages

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def local_app():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    server = subprocess.Popen([
        sys.executable, "-m", "streamlit", "run", "tests/product_compare_harness.py",
        "--server.address", "127.0.0.1", "--server.port", str(port),
        "--server.headless", "true", "--browser.gatherUsageStats", "false",
    ], cwd=ROOT)
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(origin + "/_stcore/health", timeout=1).close()
                break
            except OSError:
                time.sleep(.3)
        yield origin
    finally:
        server.terminate()
        server.wait(timeout=15)


def check_product_compare():
    with tempfile.TemporaryDirectory() as temp, local_app() as origin, sync_playwright() as pw:
        folder = Path(temp)
        out = Path(os.environ.get("OPS_SCREENSHOTS", temp))
        out.mkdir(parents=True, exist_ok=True)
        samples(folder)
        opts = {"executable_path": os.environ["OPS_TEST_EXECUTABLE"]} if os.getenv("OPS_TEST_EXECUTABLE") else {}
        browser = pw.chromium.launch(headless=True, **opts)
        page = browser.new_page(viewport={"width": 1440, "height": 1300}, accept_downloads=True)
        bad, errors, messages, requests = [], [], [], []

        def guard(route):
            req = route.request
            if not req.url.startswith(origin + "/") or req.method != "GET":
                bad.append((req.method, req.url.split("?")[0]))
                route.abort()
                return
            requests.append(req.url)
            route.continue_()

        page.route("**/*", guard)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("websocket", lambda ws: ws.on("framesent", lambda frame: messages.append(frame)))
        page.add_init_script("""window.received=[];
          window.addEventListener("message",e=>{if(e.data?.isStreamlitMessage)window.received.push(e.data.type);});""")
        page.goto(origin)
        frame = page.frame_locator('iframe[title*="hwarang_product_compare"]')
        get = frame.locator

        def save(button, name):
            with page.expect_download(timeout=30000) as d:
                get(button).click()
            d.value.save_as(out / name)

        try:
            expect(get("#browse")).to_be_visible(timeout=20000)
            get("body").evaluate("""async e => {
              const M=await import(new URL("./model.mjs",e.ownerDocument.baseURI));
              const a={name:"질병수술비",company:"Sample",product:"A",pay:"10년",term:"90세",
                premium:100,amount:1000000,renew:"미확인",monthly:true,source:{fileId:1}};
              const b={...a,condition:"최초 1회"},c={...a,company:"B",premium:0};
              const model=M.compare([a,b,c]);
              if(model.groups.length!==1||model.rows.length!==3||M.lines(model.groups[0],model.plans).length!==2)
                throw Error("lost distinct riders");
              const cells=model.groups[0].cells;
              if(!cells[2].low||cells[2].value!==0||cells[0].delta!==20)throw Error("actual zero");
              if(M.scale({...a,amount:0},100)!==null||M.eligible({...a,monthly:false}))
                throw Error("invalid normalization");
              if(M.renewal("비갱신*")!==M.UNKNOWN||M.renewal("")!==M.UNKNOWN)
                throw Error("missing renewal");
              if(M.classify({...a,name:"특정암진단"}).key===M.classify({...a,name:"암진단비"}).key)
                throw Error("condition collision");
              const {counts,suggestions}=await import(new URL("./classify.mjs",e.ownerDocument.baseURI));
              const {companyTerms,carrier}=await import(new URL("./insurers.mjs",e.ownerDocument.baseURI));
              if(counts.companies<32||counts.names<590||counts.axes<550||counts.forms<3000)
                throw Error("dictionary regression");
              for(const [company,entries] of companyTerms){
                if(carrier(company)!==company)throw Error("insurer alias");
                for(const [name,entry] of entries){
                  if(!entry||M.classify({company,name}).axis!==entry.key)throw Error("dictionary entry");
                }
              }
              for(const [name,target] of [["유싸암","유사암 진단"],["뇌혈란질환","뇌혈관질환 진단"],
                    ["허혈성심장질한진단11","허혈성심장질환 진단"]]){
                if(!M.classify({name}).uncertain||!suggestions({name}).some(x=>x.name===target))
                  throw Error("OCR must suggest only");
              }
              const full={...a,renew:"비갱신",condition:"첫 진단",frequency:"월납",
                facts:{target:"본인",diseases:"가상 질환",kcd:"TEST",trigger:"첫 진단",times:"1회",
                  facility:"제한 없음",except:"없음",waiting:"없음",reduction:"없음"}};
              if(M.assess([full,full]).status!=="동일 조건"||
                 M.assess([full,{...full,pay:"15년"}]).status!=="유사 조건"||
                 M.assess([full,{...full,facts:{...full.facts,times:"매회"}}]).status!=="범위 차이"||
                 M.assess([a,b]).status!=="판단 불가")throw Error("condition assessment");
              const {tableRows}=await import(new URL("./input.mjs",e.ownerDocument.baseURI));
              const rider=(name,extra={})=>({...a,name,...extra});
              function sameBenefit(...rows){
                const first=M.classify(rows[0]);
                if(!first.axis||rows.some(r=>M.classify(r).key!==first.key))
                  throw Error("split equivalent benefits: "+rows.map(r=>r.name).join("/"));
              }
              function distinct(...rows){
                if(new Set(rows.map(r=>M.classify(r).key)).size!==rows.length)
                  throw Error("different benefits merged: "+rows.map(r=>r.name).join("/"));
              }
              const bundled=rider("상급종합병원Ⅱ암주요치료비Ⅳ(유사암제외)_항암방사선치료비(연간1회한)",{company:"흥국화재"});
              const standalone=rider("항암방사선치료특약"), major=rider("암주요치료비-항암방사선");
              distinct(bundled,standalone,rider("암주요치료비"),rider("암주요치료비_항암약물치료비"),
                rider("암주요치료비(암수술)"),rider("암수술특약"),rider("유사암주요치료비-항암방사선"));
              sameBenefit(major,rider("암 주요 치료비 (항암방사선 치료)"),rider("암주요치료비Ⅳ_항암방사선치료비"),
                rider("항암방사선치료특약",{group:"암주요치료비"}));
              sameBenefit(bundled,rider("상급종합병원 암(유사암 제외) 주요치료비 - 항암방사선 치료(연간 1회한)"));
              sameBenefit(standalone,rider("항암방사선특약"),rider("항암방사선 치료비보장특약"));
              sameBenefit(rider("허혈심장질환진단특약"),rider("허혈성 심장질환 진단비특약"));
              sameBenefit(rider("뇌혈관질환진단비"),rider("뇌혈관진단금보장특약"));
              sameBenefit(rider("뇌혈관질환진단비"),rider("든든보장특약",{
                facts:{diseases:"뇌혈관질환",trigger:"진단 확정 시"}}));
              sameBenefit(major,rider("암주요치료비",{facts:{trigger:"항암방사선치료 시"}}));
              sameBenefit(rider("암(유사암제외)진단금"),rider("일반암진단비(유사암 제외)"));
              if(!M.classify(rider("암주요치료비-미상치료")).uncertain||
                 !M.classify(rider("든든보장특약",{source:{ocr:true},facts:{diseases:"뇌혈관질환",trigger:"진단"}})).uncertain||
                 suggestions({...major,label:"항암방사선치료"}).some(t=>t.key===M.classify(standalone).axis))
                throw Error("unverified event or unrelated suggestion");
              const {terms}=await import(new URL("./catalog.mjs",e.ownerDocument.baseURI));
              for(const [name,entry] of terms)if(M.classify({name}).axis!==entry.key)
                throw Error("catalog round trip "+name);
              distinct(major,rider("암주요치료비-항암방사선·약물치료"),rider("암주요치료비-항암양성자방사선치료"),
                rider("암주요치료비-항암약물"),rider("유사암주요치료비-항암방사선"),standalone);
              distinct(rider("순환계질환(특정질병제외)주요치료비Ⅵ_혈전제거치료비",{company:"흥국화재"}),
                rider("순환계질환혈전제거치료비"),rider("혈전제거치료비"));
              distinct(rider("상급종합병원Ⅱ암주요치료비Ⅳ(유사암제외)_암수술비",{company:"흥국화재"}),rider("암수술비"));
              distinct(rider("유사암진단비"),rider("소액암진단비"),rider("일반암진단금"),
                rider("일반암진단비(유사암제외)"),rider("재진단암진단비"));
              const split=tableRows([["보험사","상위담보명","담보명","가입금액(만원)","월보험료"],
                ["가상A","암주요치료비","항암방사선치료비",1000,9000],
                ["가상B","","항암방사선치료비",1000,100]].map((values,n)=>({values,n})),{fileId:5},{product:"예시"});
              sameBenefit(major,split[0]);sameBenefit(standalone,split[1]);
              if(split[0].original.name!=="항암방사선치료비"||M.compare(split).groups.some(g=>g.cells[0].low))
                throw Error("lost original or ranked different benefits");
              if(M.assess([full,{...full,name:"질병수술급여금특약"}]).status!=="동일 조건"||
                 M.assess([full,{...full,name:"질병수술비(최초1회한)"}]).status==="동일 조건"||
                 M.assess([major,standalone]).status==="동일 조건")throw Error("invalid equivalence");
              const mixed=M.compare([a,{...a,company:"B"},{...a,name:"상해수술비",company:M.UNKNOWN}]);
              if(mixed.groups[0].scope!=="common"||mixed.groups[1].scope!=="unknown")
                throw Error("unidentified company contaminated other comparisons");
              const three=rider("질병 1~5종 수술비(3종)");
              sameBenefit(three,rider("질병1-5종수술비ⅢQ(3종)"),rider("신질병1~5종수술비(3종)(경증간편가입)"),
                rider("질병수술비(1~5종)(제3종)"),rider("질병1종~5종수술비-3종"),rider("질병수술비(Ⅲ종)"),
                rider("질병수술비(1~5종,3종)"),rider("질병수술(1~5종)담보(3종)"),
                rider("(무)질병수술비(1~5종)특약(3종)"),rider("수술비(1~5종,질병)(3종)"),
                rider("질병1~5종수술비(3종,연간1회한도)"),rider("질병1~5종수술비(3종)(매회지급)"),
                rider("질병3종수술비"),rider("3종",{parent:"질병1~5종수술비"}),
                rider("질병수술비",{facts:{tier:"3종"}}),rider("수술비(1~5종)[질병](3종)"));
              distinct(three,rider("상해3종수술비"),rider("재해3종수술비"),rider("3종수술비"),
                rider("질병·상해3종수술비"),rider("질병1~5종수술비"),rider("질병1~3종수술비(3종)"),
                rider("질병1-7종수술비(3종)"),rider("질병1~8종수술비(3종)"),rider("질병수술비"),rider("질병2종수술비"));
              for(const bad of [rider("질병1~5종수술비(7종)"),rider("질병1~5종수술비(3종)(4종)"),
                   rider("질병수술비(상급병원한정)(3종)"),rider("질병3종수술비",{facts:{tier:"2종"}}),
                   rider("상해3종수술비",{parent:"질병1~5종수술비"})]){
                if(!M.classify(bad).uncertain||suggestions(bad).length)throw Error("ambiguous grade");
              }
              sameBenefit(rider("뇌혈관질환진단비"),rider("뇌혈관질환진단보장급여금"),rider("진단특약",{parent:"뇌혈관질환"}));
              sameBenefit(rider("상급종합병원질병입원비(1일-120일)Ⅲ"),rider("질병상급종합병원입원일당"));
              sameBenefit(rider("상해후유장해(3%~100%)"),rider("상해후유장해(3-100%)"));
              distinct(rider("상해후유장해(3-100%)"),rider("상해후유장해80%이상"),rider("질병후유장해(3-100%)"));
              sameBenefit(rider("통풍진단특약"),rider("통풍진단보장보험금"),rider("통풍진단비",{facts:{tier:"기타"}}));
              sameBenefit(rider("허혈심장질환수술비"),rider("허혈성심장질환수술보장급여금"));
              if(M.classify(major).section!==M.classify(bundled).section||
                 M.classify(major).section===M.classify(standalone).section)throw Error("parent accordion");
              const gradedRows=tableRows([["보험사","담보명","수술종별","수술분류표","월보험료","가입금액(만원)","지급횟수"],
                ["가상A","질병1-5종수술비ⅢQ(3종)","","표A",100,20,"연간 1회"],
                ["가상B","질병수술비(1~5종)","제3종","표A",110,20,"연 3회"],
                ["가상B","질병수술비(1~5종)","1종","표A",40,20,"연 2회"]].map((values,n)=>({values,n})),
                {fileId:5},{product:"예시"});
              const byTier=M.compare(gradedRows).groups;
              if(byTier.length!==2||byTier[0].axis!=="질병1종수술"||byTier[1].axis!=="질병3종수술"||
                 byTier[1].judgment!=="범위 차이"||!byTier[1].cells[1].strengths.includes("지급 횟수 더 많음")||
                 byTier[1].cells.some(c=>c.low))throw Error("graded conditions");
              const byTerms=(x,y,extra={})=>M.compare([{...full,facts:{...full.facts,...x}},
                {...full,company:"Other",facts:{...full.facts,...y},...extra}]).groups[0];
              const criteria=byTerms({kcd:"I60-I62",waiting:"30일",times:"연간1회",except:"없음"},
                {kcd:"I60,I61",waiting:"90일",times:"연간3회",except:"백내장"});
              if(criteria.cells[0].strengths.length!==3||criteria.cells[1].strengths.join()!=="지급 횟수 더 많음")
                throw Error("field comparison");
              const none=g=>!g.cells.some(c=>c.strengths.length);
              if(!none(byTerms({times:"최초1회"},{times:"연간3회"}))||
                 !none(byTerms({times:"연간1회"},{times:"치료별 연간3회"}))||
                 !none(byTerms({times:"연간1회"},{times:"연간3회"},{source:{ocr:true}}))||
                 !none(byTerms({times:"연간1회"},{times:"연간3회"},{company:full.company}))||
                 !none(byTerms({kcd:"I61,I63"},{kcd:"I60,I61,I62"}))||
                 !none(byTerms({kcd:"I60-I63"},{kcd:"I60.1"}))||
                 !none(byTerms({kcd:"I60-I63"},{kcd:"미확인"})))throw Error("unsupported advantage");
              sameBenefit(major,rider("암주요치료비-항암방사선(연간1회한도)"));
              sameBenefit(rider("뇌혈관질환진단비(최초1회한도)"),rider("뇌혈관진단특약"));
              const formatted=byTerms({kcd:"I60-I62",times:"연간1회한도"},{kcd:"I62,I60,I61",times:"연 1회"});
              if(!none(formatted)||formatted.judgment==="범위 차이")throw Error("format treated as wider scope");
              const noTable=M.compare([three,{...three,company:"Other"}]).groups[0];
              if(!noTable.rankBlocked||noTable.judgment==="동일 조건")throw Error("unverified surgery schedule");
              const {personal}=await import(new URL("./personal.mjs",e.ownerDocument.baseURI));
              const store=await personal("9".repeat(64)), other=await personal("8".repeat(64));
              const childKey=await store.idFor(split[0]);
              if(!childKey||childKey===await store.idFor({...split[0],parent:"",original:{...split[0].original,parent:""}}))
                throw Error("standalone and bundled rider used one saved rule");
              const raw={...full,original:{...full}};
              const key=await store.save(raw,{group:"수술",axis:"질병수술"});
              const cheaper={...raw,premium:9,amount:77};
              if(!key||await other.recall([{...raw}])||await store.recall([cheaper,{...raw,product:"v3"},
                {...raw,company:"B"},{...raw,original:{...raw.original,pay:"12년"}}])!==1||
                cheaper.premium!==9||cheaper.amount!==77||!cheaper.recalled)throw Error("rule isolation");
              store.clear();
              let denied=false;
              try{await personal("7".repeat(64),{get length(){throw Error("blocked")}});}catch{denied=true;}
              if(!denied)throw Error("unavailable storage");
              const D=await import(new URL("./documents.mjs",e.ownerDocument.baseURI));
              const token=(s,x,y)=>({s,x,y,w:12*s.length,h:15});
              const parts=["보험사","특약명","가입금액(만원)","월보험료","납입기간","보장기간"].flatMap(
                (v,i)=>[...v].map((ch,j)=>token(ch,i*180+j*12,10)));
              parts.push(...["다솜","예시재활치료","500","0","20년납","90세"].map((v,i)=>token(v,i*180,60)));
              const [item]=D.readTokens(parts,{ocr:true},{ }).rows;
              if(item.amount!==5000000||item.premium!==0||item.pay!=="20년납"||item.term!=="90세")
                throw Error("multi-column header");
            }""")
            assert not any("traineddata" in r or "pdf.min.mjs" in r or "jszip.min.js" in r for r in requests)
            # Start with a cold attachment. Timings are evidence, not flaky CI thresholds.
            proposal(folder)
            started = time.monotonic()
            get("#files").set_input_files(str(folder / "proposal.pdf"))
            expect(get("#add")).to_be_enabled(timeout=150000)
            elapsed = time.monotonic()-started
            print(f"PROPOSAL cold 10 pages {elapsed:.3f}s, OCR files {sum('traineddata' in x for x in requests)}, "
                  f"{get('#status').inner_text()}, warnings {get('#warnings li').count()}", flush=True)
            expect(get("#status")).to_contain_text("전체 10건")
            expect(get("#skipTitle")).to_contain_text("8쪽")
            expect(get("#warnings li")).to_have_count(0)
            assert not any("traineddata" in r or "tesseract" in r for r in requests)
            save("#excel", "proposal.xlsx")
            actual = list(openpyxl.load_workbook(out / "proposal.xlsx", data_only=True).worksheets[2].values)[6:]
            assert len(actual) == 10 and [r[5] for r in actual] == [j*1000+i for j in (3, 4) for i in range(5)]
            assert all(r[4] == 1000 and str(3+i//5)+"쪽" in r[14] for i, r in enumerate(actual))
            expect(get("#again")).to_be_visible()
            save("#again", "same-proposal.xlsx")
            assert (out / "same-proposal.xlsx").read_bytes() == (out / "proposal.xlsx").read_bytes()
            get(".base input").first.fill("2000")
            expect(get("#again")).to_be_hidden()
            page.once("dialog", lambda dialog: dialog.accept())
            get("#clear").click()
            expect(get("#notes")).to_be_hidden()
            # A real photo table below a selectable notice must never be skipped.
            # Native rows from the following pages should appear before OCR ends.
            proposal(folder, "hybrid.pdf", ["mixed", "table", "continuation", "info"])
            get("#files").set_input_files(str(folder / "hybrid.pdf"))
            expect(get("#preview")).to_be_visible(timeout=12000)
            expect(get("#peekRows")).to_contain_text("암진단비")
            expect(get("#excel")).to_be_disabled()
            expect(get("#status")).to_contain_text("전체 11건", timeout=75000)
            expect(get("#peekRows tr")).to_have_count(0)
            save("#excel", "hybrid.xlsx")
            combined = list(openpyxl.load_workbook(out / "hybrid.xlsx", data_only=True).worksheets[2].values)[-11:]
            assert combined[0][3:6] == ("골절진단비", 200, 2500) and "1쪽" in combined[0][14]
            assert "2쪽" in combined[1][14] and "3쪽" in combined[-1][14]
            assert any("traineddata" in r for r in requests)
            print("PASS product comparison - mixed PDF, early display, page order and retry download")
            assert not bad and not errors, (bad, errors)
            requests.clear()
            page.reload()
            expect(get("#browse")).to_be_visible(timeout=20000)
            assert not any("traineddata" in r or "pdf.min.mjs" in r or "jszip.min.js" in r for r in requests)
            bad.clear()
            messages.clear()
            get("#files").set_input_files(str(folder / "sample.xlsx"))
            expect(get("#status")).to_contain_text("전체 28건", timeout=15000)
            assert get(".plan").count() == 3
            assert not any("silson_local/" in r or "traineddata" in r or "pdf.min.mjs" in r for r in requests)
            next_request = len(requests)
            first = get("#grid tbody tr.benefit").first
            assert first.locator(".scaled").all_text_contents() == ["10,200원", "9,100원", "11,560원"]
            expect(first.locator(".low")).to_have_text("9,100원")
            assert "조건·원문 차이" in first.inner_text()
            first.locator(".base input").fill("3000")
            expect(first.locator(".low")).to_have_text("27,300원")
            expect(first.locator(".delta").first).to_have_text("+3,300원")
            first.locator("input[type=checkbox]").first.check()
            get("#grid tbody tr.benefit").nth(1).locator("input[type=checkbox]").nth(1).check()
            expect(get("#chosen")).to_contain_text("31,800원")
            get('[data-mode="common"]').click()
            assert get("#grid tbody tr.benefit").count() == 8
            get("body").evaluate("async e => {await e.ownerDocument.fonts.ready}")
            assert not [r for r in requests[next_request:] if "/component/" in r], requests[next_request:]
            print("PASS product comparison - changing amount, choosing riders and switching views issued no component requests")
            page.screenshot(path=out / "product-screen.png", full_page=True)
            save("#excel", "product.xlsx")
            save("#pdf", "product.pdf")
            book = openpyxl.load_workbook(out / "product.xlsx", data_only=True)
            assert book.sheetnames == ["전체 특약 비교", "환산 보험료 비교", "조합 설계"]
            assert [cell.value for cell in book.worksheets[0][6]][2:] == [3000, 30600, 1000, 9100, 2000, 23120]
            assert book.worksheets[1]["C6"].value == 30600 and book.worksheets[1]["D6"].value == 3300
            assert book.worksheets[2]["D3"].value == 31800
            data = [r for r in book.worksheets[2].values if r[1] in ("가람손보", "새봄생명", "온누리생명")]
            assert len(data) == 28 and data[8][2] == "치료" and data[8][5] == 0
            assert data[9][5] == "미가입" and data[10][4:6] == (0, "미기재") and data[11][5] == "인식 실패"
            assert data[-1][8] == "미확인" and "v2.1" in data[-1][13] and "상품 원문" in data[-1][14]
            pdf = PdfReader(out / "product.pdf")
            assert len(pdf.pages) == 1
            assert abs(float(pdf.pages[0].mediabox.width)-841.89) < .1
            assert abs(float(pdf.pages[0].mediabox.height)-595.28) < .1
            get('[data-mode="unique"]').click()
            assert get("#grid tbody tr.benefit").count() == 3
            get("#range").select_option("all")
            save("#pdf", "all-riders.pdf")
            assert len(PdfReader(out / "all-riders.pdf").pages) == 2
            get("#range").select_option("current")
            get('[data-mode="design"]').click()
            assert get("#grid tbody tr.benefit").count() == 2
            get('[data-mode="all"]').click()
            get("#query").fill("로봇")
            expect(get("#grid tbody")).to_contain_text("확인 필요")
            get("#grid tbody .pick button").first.click()
            expect(get("#origin")).to_contain_text("추가 자료")
            get("#back").click()
            get("#files").set_input_files([str(folder / "sample.pdf"), str(folder / "sample.png")])
            expect(get("#status")).to_contain_text("전체 31건", timeout=75000)
            save("#excel", "combined.xlsx")
            combined = openpyxl.load_workbook(out / "combined.xlsx", data_only=True)
            last = list(combined.worksheets[2].values)[-3:]
            assert [r[3] for r in last] == ["Example1", "Example2", "골절진단비"], last
            assert [r[5] for r in last] == [1301, 1302, 2500] and last[-1][4] == 200, last
            assert last[-1][18] == "구분 보류"
            assert any(row[18] == "일부 공통 · 3/4사" for row in combined.worksheets[2].values)
            assert "2쪽" in last[1][14] and last[1][13] == "Test-Plan (v1.3)"
            get("#query").fill("골절진단비")
            get("#grid tbody .pick button").first.click()
            expect(get("#snippet")).to_be_visible()
            expect(get("#origin")).to_contain_text("sample.png")
            get("#back").click()
            page.set_viewport_size({"width": 390, "height": 880})
            assert get("body").evaluate("e=>e.scrollWidth<=e.clientWidth+1")
            assert not bad and not errors, (bad, errors)
            assert all(not re.search(r"sample\.(xlsx|pdf|png)|Test-Plan|Example1", r) for r in requests)
            assert not any(b"sample.xlsx" in (m if isinstance(m, bytes) else m.encode()) for m in messages)
            assert set(page.evaluate("window.received")) <= {"streamlit:componentReady", "streamlit:setFrameHeight"}
            page.once("dialog", lambda dialog: dialog.accept())
            get("#clear").click()
            expect(get("#result")).to_be_hidden()
            assert get("#grid tbody tr.benefit").count() == 0
            page.set_viewport_size({"width": 1440, "height": 1300})
            get("#files").set_input_files(str(folder / "variants.xlsx"))
            expect(get("#status")).to_contain_text("전체 9건")
            assert get(".plan").count() == 3
            get('[data-mode="partial"]').click()
            assert get("#grid tbody tr.benefit").count() == 3
            get("#category").select_option("뇌심장 진단")
            assert get("#grid tbody tr.benefit").count() == 1
            get("#category").select_option("")
            get(".peek").last.click()
            expect(get("#facts")).to_contain_text("가상-코드")
            expect(get("#facts")).to_contain_text("면책기간 90일")
            get("#done").click()
            get("#basis").select_option("plan")
            assert get(".plan").count() == 4
            get('[data-mode="all"]').click()
            get("#query").fill("로봇")
            get("#grid tbody .pick button").first.click()
            expect(get("#remember")).to_be_checked()
            get('input[name="axis"]').fill("질병 재활치료")
            get("#correction .primary").click()
            expect(get("#memory")).to_contain_text("기억했습니다")
            stored = get("body").evaluate("""e=>Object.keys(localStorage).filter(s=>s.startsWith('hw.coverage.'))
                .map(k=>[k,localStorage.getItem(k)])""")
            assert len(stored) == 1 and not re.search(r"가람손보|질병|로봇|A v2|가상-코드|variants.xlsx", str(stored))
            page.reload()
            expect(get("#browse")).to_be_visible(timeout=20000)
            get("#files").set_input_files(str(folder / "variants.xlsx"))
            expect(get("#memory")).to_contain_text("내 분류 1건")
            assert get(".raw em").count() == 1
            expect(get("#grid tbody")).to_contain_text("질병재활 치료")
            get("#query").fill("로봇")
            assert get("#grid tbody .raw").count() == 4
            get("#ruleTitle").click()
            page.once("dialog", lambda dialog: dialog.accept())
            get("#rules button").first.click()
            expect(get("#ruleTitle")).to_contain_text("0건")
            assert get(".raw em").count() == 0
            get("#grid tbody .pick button").first.click()
            get('input[name="group"]').fill("재활")
            get('input[name="axis"]').fill("맞춤 재활 분류")
            get("#correction .primary").click()
            expect(get("#memory")).to_contain_text("기억했습니다")
            page.once("dialog", lambda dialog: dialog.accept())
            get("#clear").click()
            get("#files").set_input_files(str(folder / "variants.xlsx"))
            expect(get("#memory")).to_contain_text("내 분류 1건")
            expect(get("#grid tbody")).to_contain_text("맞춤 재활 분류")
            get("#ruleTitle").click()
            page.once("dialog", lambda dialog: dialog.accept())
            get("#forgetAll").click()
            expect(get("#ruleTitle")).to_contain_text("0건")
            assert not bad and not errors, (bad, errors)
            assert not any(b"variants.xlsx" in (m if isinstance(m, bytes) else m.encode()) for m in messages)
            page.once("dialog", lambda dialog: dialog.accept())
            get("#clear").click()
            bundled = openpyxl.Workbook()
            ws = bundled.active
            ws.append(["보험사", "상품명", "상위담보명", "담보명", "가입금액(만원)", "월보험료"])
            for company, parent, title, amount in [
                ("가상A", "암주요치료비", "항암방사선치료비", 6000),
                ("가상A", "", "항암약물치료비", 6500),
                ("가상A", "", "항암방사선특약", 100),
                ("가상B", "", "암주요치료비Ⅳ(항암방사선치료)", 7000),
                ("가상B", "", "암 주요 치료비-항암약물", 4800),
                ("가상B", "", "항암방사선치료특약", 180),
                ("가상A", "", "암주요치료비-수술(연간1회한)", 2300),
                ("가상B", "", "암주요치료비_암수술비(최초1회한)", 2200),
            ]:
                ws.append([company, "예시상품", parent, title, 1000, amount])
            ws.merge_cells("C2:C3")
            bundled.save(folder / "benefits.xlsx")
            get("#files").set_input_files(str(folder / "benefits.xlsx"))
            expect(get("#status")).to_contain_text("전체 8건")
            benefits = get("#grid tbody tr.benefit")
            expect(benefits).to_have_count(4)
            expect(benefits.nth(0)).to_contain_text("담보명 차이")
            expect(benefits.nth(0).locator(".low")).to_have_text("6,000원")
            expect(benefits.nth(1).locator(".low")).to_have_text("4,800원")
            expect(benefits.nth(3).locator(".low")).to_have_text("100원")
            expect(benefits.nth(2)).to_contain_text("범위 차이")
            expect(benefits.nth(2).locator(".low")).to_have_count(0)
            benefits.nth(0).locator(".base input").fill("2000")
            expect(benefits.nth(0).locator(".low")).to_have_text("12,000원")
            expect(benefits.nth(3).locator(".low")).to_have_text("100원")
            parent = get(".fold").filter(has_text="암주요치료비")
            expect(parent).to_have_count(1)
            parent.click()
            expect(benefits.nth(0)).to_be_hidden()
            expect(benefits.nth(3)).to_be_visible()
            get("#query").fill("항암약물")
            expect(get("#grid .benefit:visible")).to_have_count(1)
            get("#query").fill("")
            expect(benefits.nth(0)).to_be_hidden()
            get("#foldAll").click()
            expect(get("#grid .benefit:visible")).to_have_count(0)
            save("#excel", "benefits-out.xlsx")
            saved = openpyxl.load_workbook(out / "benefits-out.xlsx", data_only=True)
            assert saved.worksheets[2]["AA9"].value == "암주요치료비"
            assert saved.worksheets[1]["D10"].value == "조건 확인"
            page.once("dialog", lambda dialog: dialog.accept())
            get("#clear").click()
            tiered = openpyxl.Workbook()
            ws = tiered.active
            ws.append(["보험사", "상품명", "담보명", "수술종별", "월보험료", "가입금액(만원)", "지급횟수", "질병코드"])
            ws.append(["가상A", "예시", "질병1-5종수술비ⅢQ(3종)", "", 150, 20, "연간 1회", ""])
            ws.append(["가상B", "예시", "질병수술비(1~5종)", "3종", 180, 20, "연간 3회", ""])
            ws.append(["가상B", "예시", "질병수술비(1~5종)", "1종", 110, 20, "연간 1회", ""])
            ws.append(["가상A", "예시", "뇌혈관질환진단비", "", 250, 1000, "", "I60-I63"])
            ws.append(["가상B", "예시", "뇌혈관진단보장급여금", "", 180, 1000, "", "I60,I61"])
            tiered.save(folder / "tiered.xlsx")
            get("#files").set_input_files(str(folder / "tiered.xlsx"))
            expect(get("#status")).to_contain_text("전체 5건")
            expect(benefits).to_have_count(3)
            expect(benefits.nth(1)).to_contain_text("수술분류표 확인")
            expect(benefits.nth(1).locator(".strength")).to_have_text("지급 횟수 더 많음")
            expect(benefits.nth(2).locator(".strength")).to_have_text("질병코드 범위 더 넓음")
            benefits.nth(1).locator("input[type=checkbox]").first.check()
            page.set_viewport_size({"width": 390, "height": 880})
            toggle = get(".fold").filter(has_text="질병 종수술")
            toggle.click()
            expect(toggle).to_have_attribute("aria-expanded", "false")
            expect(benefits.nth(1)).to_be_hidden()
            toggle.click()
            expect(benefits.nth(1).locator("input[type=checkbox]").first).to_be_checked()
            assert get("body").evaluate("e=>e.scrollWidth<=e.clientWidth+1")
            page.set_viewport_size({"width": 1440, "height": 1300})
            benefits.nth(1).locator(".peek").click()
            expect(get("#facts")).to_contain_text("지급 횟수 더 많음")
            get("#done").click()
            save("#excel", "tiered-out.xlsx")
            result = openpyxl.load_workbook(out / "tiered-out.xlsx", data_only=True)
            assert result.worksheets[2]["AC9"].value == "질병코드 범위 더 넓음"
            assert result.worksheets[2]["AC10"].value == "지급 횟수 더 많음"
            page.once("dialog", lambda dialog: dialog.accept())
            get("#clear").click()
            get("#files").set_input_files(str(out / "tiered-out.xlsx"))
            expect(get("#status")).to_contain_text("전체 5건")
            expect(benefits).to_have_count(3)
            expect(benefits.nth(1).locator(".strength")).to_have_text("지급 횟수 더 많음")
            page.once("dialog", lambda dialog: dialog.accept())
            get("#clear").click()
            proposals = [carrier_pages(folder, n, n+1, 120) for n in range(1, 13)]
            requests.clear()
            get("#files").set_input_files([str(path) for path in proposals])
            expect(get("#status")).to_contain_text("전체 1440건", timeout=90000)
            assert not any("traineddata" in r or "tesseract" in r for r in requests)
            assert get(".plan").count() == 12
            assert "가상인" not in get("#grid").inner_text()
            save("#excel", "volume.xlsx")
            batch = openpyxl.load_workbook(out / "volume.xlsx", read_only=True, data_only=True)
            detail = [r for r in batch.worksheets[2].values if len(r) > 17 and isinstance(r[17], int)]
            assert len(detail) == 1440
            for number, r in enumerate(detail):
                plan, row = divmod(number, 120)
                assert r[1] == f"가상{plan+1}손보"
                assert r[3:6] == (f"신규 재활치료 {row}", 1500, (plan+1)*100+row)
                assert f"{plan+2+row//30}쪽" in r[14]
                assert not re.search("가상인|sample-person|가상예시특약", str(r))
            assert not bad and not errors
            print("PASS proposal tables, privacy, 12 issuers and 1440 independent premiums")
            print("PASS product comparison - distinct plans, scope, saved correction isolated by insurer, version and condition, removal")
            print("PASS product comparison - 28 spreadsheet, 2 PDF pages, 1 Korean OCR, 3 sheets, A4 landscape, offline")
        except Exception:
            import traceback
            (out/"product-diagnostics.txt").write_text(
                traceback.format_exc() + "\n" + repr((bad, errors, requests[-20:])), encoding="utf-8")
            page.screenshot(path=out / "product-failure.png", full_page=True, timeout=5000)
            print("Product component diagnostics", bad, errors, [x.url for x in page.frames])
            print(page.locator("body").inner_text()[:900])
            if len(page.frames) > 1:
                print(page.frames[-1].locator("body").inner_text()[:900])
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    check_product_compare()
