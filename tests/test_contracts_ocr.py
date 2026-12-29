"""WORKSPACE browser OCR · only synthetic identities and program fixtures."""
import ast
from base64 import b64decode
import gzip
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from modules.consultation import contracts_ocr as reader
from modules.shared import identity_state
from modules.shared.hwarang_auth import HwarangAuthError
from modules.shared.permissions import default_granted_codes
from modules.shell import navigation
from modules.shell.app_registry import APP_BY_ID, ROLE_PERMISSIONS, home_tools


def session():
    return {
        "password_correct": True, "login_user": "Basic",
        "hw_app_access": {"workspace": True},
        "hw_feature_permissions": {reader.PERMISSION, "workspace.customer_materials"},
        "hwarang_auth": {"profile": {"id": "fixture", "is_active": True}},
    }


def test_transfer_db_label():
    spec = APP_BY_ID[reader.TOOL]
    assert spec.label == "이관 DB정리"
    assert "이미지" in spec.keywords and "엑셀" in spec.keywords
    view = (reader.ASSETS / "view.html.in").read_text()
    assert "<h1>이관 DB정리</h1>" in view
    assert "<title>이관 DB정리 · HWARANG WORKSPACE</title>" in view
    assert "HWARANG <span>WORKSPACE</span>" in view.split("</header>")[0]
    assert "HWARANG WORKSPACE" in view.split("<footer>")[1].split("</footer>")[0]


def test_permission_is_default_but_revocation_and_live_gate_are_enforced(monkeypatch):
    assert reader.PERMISSION in default_granted_codes()
    assert all(reader.TOOL not in ids for ids in ROLE_PERMISSIONS.values())
    assert home_tools("consult").count(reader.TOOL) == 1
    state = session()
    monkeypatch.setattr(navigation.st, "session_state", state)
    assert reader.TOOL in navigation.allowed_ids("Basic")
    state["hw_feature_permissions"].remove(reader.PERMISSION)
    assert "image_to_pdf" in navigation.allowed_ids("Basic")
    assert navigation.normalize_route(reader.TOOL, "Admin") == "home"


@pytest.mark.parametrize("invalid", ["login", "app", "feature", "profile", "active"])
def test_direct_entry_fails_closed(monkeypatch, invalid):
    state = session()
    if invalid == "login":
        state["password_correct"] = False
    elif invalid == "app":
        state["hw_app_access"]["workspace"] = False
    elif invalid == "feature":
        state["hw_feature_permissions"].remove(reader.PERMISSION)
    elif invalid == "profile":
        state["hwarang_auth"] = {}
    else:
        state["hwarang_auth"]["profile"]["is_active"] = False
    component = Mock()
    monkeypatch.setattr(reader.st, "session_state", state)
    monkeypatch.setattr(reader.st, "error", Mock())
    monkeypatch.setattr(reader, "_component", component)
    assert reader.TOOL not in navigation.allowed_ids("Admin")
    reader.run()
    component.assert_not_called()


def test_open_and_each_batch_use_server_identity(monkeypatch):
    state, component, db = session(), Mock(), Mock()
    monkeypatch.setattr(reader.st, "session_state", state)
    monkeypatch.setattr(reader, "_component", component)
    monkeypatch.setattr(reader.SupabaseConfig, "from_mapping", lambda _: None)
    monkeypatch.setattr(reader, "HwarangAuthService", lambda _: db)
    monkeypatch.setattr(reader, "_page", Mock(return_value="synthetic-frame"))
    key = f"hw_contracts_fixture_{reader.COMPONENT_VERSION}"
    nonce = "a" * 32
    state["hw_contracts_fixture"] = {"kind": "batch", "nonce": nonce}
    reader.run()
    assert component.call_args.kwargs["key"] == key
    assert component.call_args.kwargs["response"] is None
    for invalid in (None, {}, {"kind": "hello", "nonce": nonce, "file": "reject"},
                    {"kind": "batch", "nonce": nonce, "user_id": "other"},
                    {"kind": "unknown", "nonce": nonce}, {"kind": "hello", "nonce": "bad"}):
        state[key] = invalid
        reader.run()
        assert component.call_args.kwargs["markup"] is None
    db._request.assert_not_called()
    for kind, valid in [("hello", False), ("hello", True), ("batch", True), ("batch", False)]:
        state[key] = {"kind": kind, "nonce": nonce}
        db._request.return_value = {"allowed": valid, "reader": "test"}
        reader.run()
        db._request.assert_called_once_with("POST", "/rest/v1/rpc/workspace_contract_image_gate", admin=True,
                                            json={"p_user_id": "fixture", "p_open": kind == "hello"})
        db._request.reset_mock()
        args = component.call_args.kwargs
        assert args["response"]["allowed"] is valid
        assert "reader" not in args["response"]
        assert args["markup"] == ("synthetic-frame" if valid and kind == "hello" else None)
    db._request.side_effect = HwarangAuthError("offline")
    reader.run()
    assert component.call_args.kwargs["response"]["allowed"] is False


def test_browser_assets_and_private_source():
    with pytest.raises(ValueError):
        reader._page("not approved")
    assets = reader.ASSETS
    vendor = reader.ROOT / "silson_local" / "vendor"
    for path, expected in (
        (assets / "tesseract-core.wasm.gz", "34e8d50cac216427d86bf397d610fdd9f49492539bbcdfbfccc4eda20c810bea"),
        (vendor / "kor.traineddata.gz", "6b85e11d9bbf07863b97b3523b1b112844c43e713df8b66418a081fd1060b3b2"),
        (vendor / "eng.traineddata.gz", "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"),
    ):
        assert sha256(gzip.decompress(path.read_bytes())).hexdigest() == expected
    assert not (reader.ROOT / "contracts_workspace.html").exists()
    assert "connect-src 'none'" in (assets / "view.html.in").read_text()
    bridge = (reader.ROOT / "contracts_bridge/index.html").read_text()
    assert "allow-same-origin" not in bridge and 'allow-scripts allow-downloads' in bridge
    assert "value:{kind,nonce}" in bridge
    controller = (assets / "controller.js").read_text()
    assert "authorizeWorkspaceBatch" in controller
    settle = controller.split("function settle(", 1)[1].split("function engineRequest(", 1)[0]
    assert "prepareBook(out)" in settle and "downloadBook" not in settle
    assert "preparedBook=H.makeBook(" in controller
    assert "$('export').onclick=downloadBook;" in controller
    assert controller.count("downloadBook") == 2  # declaration and click handler only
    assert '<a id="outputName" download hidden>' in (assets / "view.html.in").read_text()
    assert controller.count("URL.createObjectURL(preparedBook)") == 1
    invalidate = controller.split("function invalidateBook(){", 1)[1].split("}", 1)[0]
    assert "URL.revokeObjectURL(link.href)" in invalidate and "removeAttribute('href')" in invalidate
    assert "자동 다운로드" not in controller + (assets / "view.html.in").read_text()
    assert all(word not in controller for word in ("localStorage", "sessionStorage", "indexedDB", "fetch("))


def test_phone_extension_is_packaged_in_worker_only(monkeypatch):
    sample = "/* synthetic reader */"
    monkeypatch.setattr(reader, "READER_SHA256", sha256(sample.encode()).hexdigest())
    page = reader._page.__wrapped__(sample)
    assert f"이관 DB정리 {reader.COMPONENT_VERSION} 시험판" in page
    worker = b64decode(page.split('id="engine">', 1)[1].split('<', 1)[0]).decode()
    extension = (reader.ASSETS / "phone_tooltips.js").read_text()
    refinement = (reader.ASSETS / "recognition.js").read_text()
    assert refinement not in page
    assert worker.index(extension) < worker.index(refinement) < worker.index("self.onmessage=async")
    assert all(word not in refinement for word in ("fetch(", "console.", "localStorage", "indexedDB"))
    assert extension not in page
    assert worker.index(sample) < worker.index(extension) < worker.index("self.onmessage=async")


@pytest.mark.skipif(not shutil.which("node"), reason="Node required for the worker regression")
def test_phone_tooltip_regression():
    subprocess.run(["node", "--test", "tests/contracts_phone.test.cjs"], check=True, timeout=30)


def test_refresh_isolates_only_this_feature():
    tree = ast.parse(Path("app.py").read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "refresh_authenticated")
    profile = {"id": "fixture", "role": "user", "is_active": True}
    prev = {"profile": profile, "feature_permissions": [reader.PERMISSION, "other"]}
    state = {"hwarang_auth": prev, "active_app": "analyzer", "draft": "keep", "ws_allowed_ids": [reader.TOOL, "analyzer"]}
    env = {"st": SimpleNamespace(session_state=state), "reconcile_identity": identity_state.reconcile_identity}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "app.py", "exec"), env)
    auth = Mock()
    auth.refresh.return_value = dict(prev, feature_permissions=["other"])
    assert not env["refresh_authenticated"](auth)
    assert state["draft"] == "keep" and state["ws_allowed_ids"] == ["analyzer"]
    state.update(hwarang_auth=prev, active_app=reader.TOOL)
    assert env["refresh_authenticated"](auth) and state["active_app"] == "home"
    state.update(hwarang_auth=prev)
    auth.refresh.return_value = dict(prev, feature_permissions=[])
    assert env["refresh_authenticated"](auth) and "draft" not in state


@pytest.mark.skipif(not shutil.which("node"), reason="Node required for the worker regression")
def test_local_recognition_and_excel_checks(tmp_path):
    from openpyxl import load_workbook
    subprocess.run(["node", "--test", "tests/contracts_recognition.test.cjs"], check=True, timeout=30)
    path = tmp_path / "synthetic.xlsx"
    subprocess.run(["node", "-e", """
        const fs = require('node:fs');
        globalThis.HWContract = {fields:[...'ABCDEFGHIJKLMNOP'],isDay:()=>true,valid:()=>true};
        require('./modules/consultation/contracts_v13/xlsx.js');
        const row = ['010-0000-****','한영민','','','한명민','','가상CI(V2.0)',
                     '2024.01.01','2044.01.01','35,000','20년납','36','','','','80003****'];
        const book = HWContract.makeBook([row,row],[[6,7,9,11],[15]]);
        book.arrayBuffer().then(data=>fs.writeFileSync(process.argv[1],new Uint8Array(data)));
    """, str(path)], check=True, timeout=30)
    sheet = load_workbook(path).active
    assert sheet.max_row == 3 and sheet.max_column == 16
    assert sheet["P2"].value == sheet["P3"].value == "80003****"
    assert sheet["G2"].value == "가상CI(V2.0)"
    assert sheet["H2"].value.year == 2024 and sheet["J2"].value == 35000 and sheet["L2"].value == 36
    assert sheet["A3"].fill.fgColor.rgb == "FFF3F5F7"
    yellow = set()
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            assert cell.alignment.horizontal == cell.alignment.vertical == "center"
            assert cell.border.bottom.style == "medium"
            if cell.fill.fgColor.rgb == "FFFFE7A6":
                yellow.add(cell.coordinate)
    assert yellow == {"G2", "H2", "J2", "L2", "P3"}
