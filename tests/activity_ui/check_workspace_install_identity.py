"""Synthetic PWA identity and same-origin launch checks. Never contacts production."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "static"
BRIDGE = (ROOT / "modules/shell/workspace_install.html").read_text(encoding="utf-8").split(
    '<script type="text/plain" id="workspace-install-source">', 1
)[1].split("</script>", 1)[0]
PREFIX = "/~/+/"
STATIC_PREFIX = PREFIX + "app/static/"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/":
            body = '<!doctype html><title>Streamlit</title><link rel="manifest" href="/default.json"><iframe src="/~/+/"></iframe>'
        elif path == PREFIX:
            body = ('<!doctype html><title>Streamlit</title><input aria-label="아이디">'
                    '<input type="password" aria-label="비밀번호"><button>홈 화면에 추가</button>'
                    '<script>' + BRIDGE + '</script>')
        elif path.startswith(STATIC_PREFIX):
            file = STATIC / path.removeprefix(STATIC_PREFIX)
            if file.name not in {"workspace-launch.html", "workspace-manifest.json",
                                 "workspace-icon-192.png", "workspace-icon-512.png",
                                 "workspace-icon-180.png", "workspace-icon-maskable.png"} or not file.is_file():
                self.send_error(404)
                return
            body = file.read_bytes()
            mime = "text/html" if file.suffix == ".html" else "application/json" if file.suffix == ".json" else "image/png"
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        elif path == "/default.json":
            body = '{"id":"/","name":"Streamlit","start_url":"/","display":"standalone"}'
        else:
            self.send_error(404)
            return
        payload = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json" if path.endswith(".json") else "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def main():
    manifest = json.loads((STATIC / "workspace-manifest.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "/" and manifest["scope"] == "/"
    assert manifest["name"] == manifest["short_name"] == "화랑 WORKSPACE"
    assert manifest["display"] == "standalone"
    assert manifest["start_url"] == "./workspace-launch.html"
    assert [i["src"] for i in manifest["icons"]] == [
        "workspace-icon-192.png", "workspace-icon-512.png", "workspace-icon-maskable.png"]
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    expected_manifest = origin + STATIC_PREFIX + "workspace-manifest.json"
    try:
        with sync_playwright() as p:
            opts = {"headless": True}
            if os.environ.get("HW_LOCAL_CHROMIUM"):
                opts["executable_path"] = os.environ["HW_LOCAL_CHROMIUM"]
            browser = p.chromium.launch(**opts)
            page = browser.new_page(viewport={"width": 412, "height": 915}, is_mobile=True,
                                    user_agent="Mozilla/5.0 (Linux; Android 14) Mobile")
            page.goto(origin)
            expect(page.locator('link[rel="manifest"]')).to_have_attribute("href", expected_manifest)
            expect(page.locator('meta[name="application-name"]')).to_have_attribute("content", "화랑 WORKSPACE")
            # Simulate Cloud shell replacing and duplicating the manifest after load.
            page.evaluate("""() => {
                document.querySelector('link[rel=manifest]').href='/default.json';
                const m=document.createElement('link');m.rel='manifest';m.href='/default.json';
                document.head.prepend(m);
            }""")
            expect(page.locator('link[rel="manifest"]')).to_have_count(1)
            expect(page.locator('link[rel="manifest"]')).to_have_attribute("href", expected_manifest)
            page.goto(origin + STATIC_PREFIX + "workspace-launch.html")
            expect(page).to_have_title("화랑 WORKSPACE")
            expect(page.locator('link[rel="manifest"]')).to_have_attribute("href", expected_manifest)
            inner = page.frame_locator("iframe")
            expect(inner.get_by_role("textbox", name="아이디")).to_be_visible()
            inner.get_by_role("textbox", name="아이디").fill("synthetic-only")
            expect(inner.get_by_role("textbox", name="아이디")).to_have_value("synthetic-only")
            expect(page).to_have_title("화랑 WORKSPACE")
            assert page.url == origin + STATIC_PREFIX + "workspace-launch.html"
            browser.close()
        print("PASS stable manifest ID, duplicate/reset recovery, branded launch, same-origin synthetic login")
    finally:
        server.shutdown()
        server.server_close()

def actual_streamlit_static_launch():
    """Check cold static entry, real pinned Streamlit iframe, input and download on fictional data."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copytree(STATIC, root / "static", ignore=shutil.ignore_patterns("*.woff2", "*.webp"))
        (root / "app.py").write_text("""import streamlit as st
st.set_page_config(page_title="Synthetic inner title")
st.text_input("아이디")
st.text_input("비밀번호", type="password")
st.download_button("테스트 다운로드", b"fictional", "test.txt")
""", encoding="utf-8")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        proc = subprocess.Popen([sys.executable, "-m", "streamlit", "run", str(root / "app.py"),
            "--server.headless=true", f"--server.port={port}", "--server.address=127.0.0.1",
            "--server.enableStaticServing=true", "--browser.gatherUsageStats=false"],
            cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=.2):
                        break
                except OSError:
                    if proc.poll() is not None:
                        raise RuntimeError("Synthetic Streamlit failed to start")
                    time.sleep(.2)
            origin = f"http://127.0.0.1:{port}"
            launch = origin + "/app/static/workspace-launch.html"
            with urlopen(launch, timeout=10) as response:
                assert response.headers.get_content_type() == "text/html"
                assert "<title>화랑 WORKSPACE</title>" in response.read().decode("utf-8")
            with sync_playwright() as p:
                opts = {"headless": True}
                if os.environ.get("HW_LOCAL_CHROMIUM"):
                    opts["executable_path"] = os.environ["HW_LOCAL_CHROMIUM"]
                browser = p.chromium.launch(**opts)
                page = browser.new_page(viewport={"width": 412, "height": 915}, is_mobile=True, accept_downloads=True)
                page.goto(launch)
                expect(page).to_have_title("화랑 WORKSPACE")
                inner = page.frame_locator("iframe")
                field = inner.get_by_label("아이디", exact=True)
                expect(field).to_be_visible(timeout=30000)
                field.fill("synthetic-only")
                expect(field).to_have_value("synthetic-only")
                with page.expect_download() as download:
                    inner.get_by_role("button", name="테스트 다운로드").click()
                assert download.value.suggested_filename == "test.txt"
                assert Path(download.value.path()).read_bytes() == b"fictional"
                expect(page).to_have_title("화랑 WORKSPACE")
                browser.close()
            print("PASS pinned Streamlit static HTML cold start, fictional input/download, title unchanged")
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    main()
    actual_streamlit_static_launch()
