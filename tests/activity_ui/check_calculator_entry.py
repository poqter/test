"""Browser-only calculator cutover check; all auth and requests are synthetic."""
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[2]
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
BASE = f"http://127.0.0.1:{port}"

with tempfile.TemporaryDirectory() as temp:
    fixture = Path(temp) / "entry.py"
    fixture.write_text(f"""
import runpy, sys
from urllib.parse import urlsplit
sys.path.insert(0, {str(ROOT)!r})
from modules.activity import device, launch
from modules.shared.hwarang_auth import HwarangAuthService, SupabaseConfig, HwarangAuthError
from modules.shared.permissions import CALCULATOR_GROUP_PERMISSION
def identity(allowed=True):
    return dict(profile=dict(id='fixture',login_id='fixture',role='user',is_active=True),
                app_access=dict(workspace=True,calculator=allowed), access_token='synthetic',
                refresh_token='synthetic',feature_permissions=[CALCULATOR_GROUP_PERMISSION['보험 기본']])
device.synchronize = lambda *_: None
SupabaseConfig.from_mapping = classmethod(lambda *_: SupabaseConfig('http://127.0.0.1:1','synthetic','synthetic'))
HwarangAuthService.workspace_permission_role = lambda *_: 'Basic'
HwarangAuthService.sign_in = lambda _,login,*__: identity(login!='denied')
HwarangAuthService.refresh = lambda _,state: state
def issue(_, **kwargs):
    assert kwargs['target_app'] == 'workspace'
    return {BASE!r} + '/?' + urlsplit(kwargs['target_url']).query + '&launch=synthetic'
HwarangAuthService.create_launch_ticket = issue
def accept(_,ticket,*__,**___):
    if ticket != 'synthetic':
        raise HwarangAuthError('연결 시간이 만료되었습니다.')
    return identity()
launch.accept_launch = accept
runpy.run_path({str(ROOT / 'app.py')!r},run_name='__main__')
""", encoding="utf-8")
    command = [sys.executable, "-m", "streamlit", "run", str(fixture),
               f"--server.port={port}", "--server.address=127.0.0.1",
               "--server.headless=true", "--browser.gatherUsageStats=false"]
    server = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=.2):
                    break
            except OSError:
                time.sleep(.2)
        else:
            raise RuntimeError("Synthetic Workspace did not start")

        def sign_in(page, user="tester"):
            page.get_by_label("아이디", exact=True).fill(user)
            page.get_by_label("비밀번호", exact=True).fill("fixture")
            page.get_by_role("button", name="로그인", exact=True).click()

        def local_only(context):
            context.route("**/*", lambda route: (
                route.continue_() if urlsplit(route.request.url).hostname == "127.0.0.1"
                else route.abort()))

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=["--no-sandbox"])
            phone = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            local_only(phone)
            direct = phone.new_page()
            direct.goto(BASE + "/?view=calculator")
            expect(direct.get_by_label("비밀번호", exact=True)).to_be_visible()
            sign_in(direct)
            expect(direct.get_by_role("heading", name="종합 계산기 센터")).to_be_visible()
            assert parse_qs(urlsplit(direct.url).query) == {"view": ["calculator"]}
            expect(direct.get_by_test_id("stSidebar")).to_have_attribute("aria-expanded", "false")

            search = direct.get_by_placeholder("예: 노후 생활비, 자녀 증여, 보험료")
            search.fill("보험나이")
            search.press("Enter")
            cards = direct.locator('[class*="st-key-hwcalc_card_"]').filter(has_text="보험나이")
            cards.first.get_by_role("button").first.click()
            direct.get_by_role("button", name="새 탭 ↗").click()
            dialog = direct.get_by_role("dialog")
            with phone.expect_page() as popup:
                dialog.frame_locator("iframe").get_by_role("link", name="새 탭으로 열기 ↗").click()
            isolated = popup.value
            expect(isolated.locator(".hw-calc-isolated-marker")).to_have_count(1)
            expect(isolated.get_by_test_id("stSidebar")).to_be_hidden()
            expect(isolated.get_by_role("button", name="← WORKSPACE 홈")).to_have_count(0)
            expect(isolated.get_by_role("button", name="예시 입력", exact=True)).to_be_visible()
            isolated.get_by_role("button", name="예시 입력", exact=True).click()
            isolated.get_by_role("button", name="계산하기", exact=True).click()
            pdf = isolated.get_by_role("button", name="결과 PDF 저장")
            expect(pdf).to_be_visible()
            with isolated.expect_download() as output:
                pdf.click()
            assert Path(output.value.path()).read_bytes().startswith(b"%PDF-")
            assert "launch" not in parse_qs(urlsplit(isolated.url).query)
            expect(dialog.get_by_text("계산기 새 탭 열기", exact=True)).to_be_visible()

            denied = phone.new_page()
            denied.goto(BASE + "/?view=calculator")
            sign_in(denied, "denied")
            expect(denied.get_by_text("종합 계산기 센터 이용 권한이 없습니다.")).to_be_visible()

            desktop = browser.new_context(viewport={"width": 1440, "height": 900})
            local_only(desktop)
            home = desktop.new_page()
            home.goto(BASE + "/")
            sign_in(home)
            card = home.locator(".st-key-brand_tile_quick_calculators button")
            card.click()
            expect(home.get_by_role("heading", name="종합 계산기 센터")).to_be_visible()
            home.get_by_role("button", name="← WORKSPACE 홈").click()
            expect(card).to_be_visible()
            for page in (direct, isolated, denied, home):
                expect(page.get_by_test_id("stException")).to_have_count(0)
            browser.close()
        print("PASS calculator direct login, limited account, isolated new tab and desktop Workspace card")
    finally:
        server.terminate()
        server.wait(timeout=10)
