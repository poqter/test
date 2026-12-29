"""WORKSPACE gate for the browser-only contract reader. No document transport."""
from __future__ import annotations

from base64 import b64encode
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re

import streamlit as st
import streamlit.components.v1 as components

from modules.shared.hwarang_auth import HwarangAuthError, HwarangAuthService, SupabaseConfig
from modules.shared.permissions import WORKSPACE_APP_PERMISSION

TOOL = "contract_image_excel"
PERMISSION = WORKSPACE_APP_PERMISSION[TOOL]
COMPONENT_VERSION = "1.4.2"
READER_SHA256 = "9ac47614a861da5cc1f54ca4edf55e61088c3f384b63240360aedd707ba7ad93"
ROOT = Path(__file__).parent
ASSETS = ROOT / "contracts_v13"
DENIED = "이관 DB정리 이용 권한이 없습니다."
UNAVAILABLE = "이용 권한을 확인하지 못했습니다. 잠시 후 다시 시도해 주세요."
_component = components.declare_component("hwarang_contracts_bridge", path=str(ROOT / "contracts_bridge"))


def _base64(blob: bytes) -> str:
    return b64encode(blob).decode("ascii")


@lru_cache(maxsize=1)
def _page(reader: str) -> str:
    # Cache public/static program bytes only. Never cache the permission decision.
    if not isinstance(reader, str) or sha256(reader.encode()).hexdigest() != READER_SHA256:
        raise ValueError("Invalid 1.3 reader")
    def asset(name):
        return (ASSETS / name).read_text(encoding="utf-8")

    worker = "\n".join((asset("tesseract-core.js"), reader, asset("phone_tooltips.js"), asset("recognition.js"), asset("worker.js")))
    # Both language files decompress to the exact bytes shipped in 1.3.
    vendor = ROOT / "silson_local" / "vendor"
    files = (ASSETS / "tesseract-core.wasm.gz", vendor / "kor.traineddata.gz", vendor / "eng.traineddata.gz")
    models = "|".join(_base64(path.read_bytes()) for path in files)
    # Small, explicitly fictional PC captures for the optional in-app walkthrough.
    # These are static input pixels, never extracted values or user attachments.
    samples = ("example-1.png", "example-3.png", "example-4.webp", "example-5.webp", "example-8.webp")
    examples = {name: _base64((ASSETS / name).read_bytes()) for name in samples}
    # The sandboxed reader cannot fetch network resources. Embed the same local typeface once.
    font = _base64((ROOT.parent / "shared" / "fonts" / "LINESeedKR-Bd.woff2").read_bytes())
    return (
        asset("view.html.in").replace("{{workspace_font}}", font).replace("{{component_version}}", COMPONENT_VERSION)
        + "<script>" + reader + asset("xlsx.js") + "</script>"
        + '<script type="application/octet-stream" id="engine">' + _base64(worker.encode()) + '</script>'
        + '<script type="application/octet-stream" id="models">' + models + '</script>'
        + '<script type="application/json" id="examples">' + json.dumps(examples) + '</script>'
        + "<script>" + asset("controller.js") + "</script></body></html>"
    )


def _message(event):
    if not isinstance(event, dict) or set(event) != {"kind", "nonce"}:
        return None
    nonce = event["nonce"]
    if event["kind"] not in ("hello", "batch") or not isinstance(nonce, str) or not re.fullmatch("[a-f0-9]{32}", nonce):
        return None
    return event


def _check(uid, request):
    opening = request["kind"] == "hello"
    try:
        auth = HwarangAuthService(SupabaseConfig.from_mapping(st.secrets))
        result = auth._request(
            "POST", "/rest/v1/rpc/workspace_contract_image_gate", admin=True,
            json={"p_user_id": uid, "p_open": opening},
        )
        if not isinstance(result, dict) or result.get("allowed") is not True:
            return dict(request, allowed=False, reason=DENIED), None
        page = _page(result.get("reader")) if opening else None
        return dict(request, allowed=True), page
    except (HwarangAuthError, KeyError, OSError, ValueError, TypeError):
        return dict(request, allowed=False, reason=UNAVAILABLE), None


def run() -> None:
    from modules.shell.navigation import allowed_ids

    session = st.session_state
    profile = (session.get("hwarang_auth") or {}).get("profile") or {}
    uid = str(profile.get("id") or "")
    if (not uid or not session.get("password_correct") or not profile.get("is_active")
            or not (session.get("hw_app_access") or {}).get("workspace")
            or PERMISSION not in (session.get("hw_feature_permissions") or ())
            or TOOL not in allowed_ids(session.get("login_user"))):
        st.error(DENIED)
        return
    # The bridge sets its child srcdoc once. Reopen it when the bundled worker changes.
    key = f"hw_contracts_{uid}_{COMPONENT_VERSION}"
    request = _message(session.get(key))
    response, page = _check(uid, request) if request else (None, None)
    _component(key=key, response=response, markup=page, default=None)
