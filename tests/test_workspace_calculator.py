"""Calculator integration checks through the actual Workspace entrypoint."""
from copy import deepcopy
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from streamlit.testing.v1 import AppTest

from modules.activity import device, launch
from modules.shared.hwarang_auth import HwarangAuthService, SupabaseConfig
from modules.calculators.hwarang_calculator_center import ITEM_IDS
from modules.shared.permissions import CALCULATOR_GROUP_PERMISSION
from modules.shell.app_registry import APP_BY_ID
from modules.shell.workspace_v2 import _matches

ROOT = Path(__file__).resolve().parents[1]
ID, NAME = next((key, value) for key, value in ITEM_IDS.items() if "보험나이" in value)
PERMISSION = CALCULATOR_GROUP_PERMISSION["보험 기본"]


def identity(*, calculator=True, group=True):
    return {
        "profile": {"id": "test-worker", "role": "user", "login_id": "tester", "is_active": True},
        "access_token": "fixture_access", "refresh_token": "fixture_refresh",
        "app_access": {"workspace": True, "calculator": calculator},
        "feature_permissions": [PERMISSION] if group else [],
    }


@pytest.fixture
def fixture_auth(monkeypatch):
    issued = []
    monkeypatch.setattr(device, "synchronize", lambda *_: None)
    monkeypatch.setattr(SupabaseConfig, "from_mapping", classmethod(
        lambda *_: SupabaseConfig("http://127.0.0.1:1", "pub", "secret")))
    monkeypatch.setattr(HwarangAuthService, "refresh", lambda _, current: deepcopy(current))
    monkeypatch.setattr(HwarangAuthService, "sign_in", lambda *_: identity())
    monkeypatch.setattr(HwarangAuthService, "workspace_permission_role", lambda *_: "Basic")
    monkeypatch.setattr(launch, "accept_launch", lambda _, ticket, current, **opts: identity())
    def issue(_, **details):
        issued.append(details)
        return details["target_url"] + "&launch=fixture_ticket"
    monkeypatch.setattr(HwarangAuthService, "create_launch_ticket", issue)
    return issued


def open_workspace(auth=None, **params):
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15)
    app.query_params.update(params)
    if auth:
        app.session_state["hwarang_auth"] = auth
        app.session_state["password_correct"] = True
    return app


def test_direct_address_requires_login_and_continues_into_calculator(fixture_auth):
    app = open_workspace(view="calculator").run()
    assert not app.exception
    assert any(btn.label == "로그인" for btn in app.button)
    assert not any(btn.label == "전체 계산기" for btn in app.button)
    app.text_input[0].set_value("tester")
    app.text_input[1].set_value("fixture")
    next(btn for btn in app.button if btn.label == "로그인").click().run()
    assert not app.exception
    assert app.session_state["active_app"] == "quick_calculators"
    assert app.query_params["view"] == ["calculator"]
    assert any(btn.label == "전체 계산기" for btn in app.button)
    assert not fixture_auth


@pytest.mark.parametrize("calculator,group", [(False, True), (True, False)])
def test_direct_single_route_cannot_bypass_permission(fixture_auth, calculator, group):
    app = open_workspace(identity(calculator=calculator, group=group),
                         view="calculator", single="1", calc=ID).run()
    assert not app.exception
    assert ("권한" in " ".join([x.value for x in app.error] + [x.value for x in app.warning]))
    assert not app.number_input
    assert not app.get("download_button")
    assert not app.sidebar.button


def test_new_tab_only_renders_selected_calculator_and_keeps_original(fixture_auth):
    original = open_workspace(identity(), view="calculator", calc=ID).run()
    assert not original.exception
    original.session_state["other_workspace_draft"] = "unchanged"
    original.button(key="hwcalc_single_tab").click().run()
    assert not original.exception
    assert len(fixture_auth) == 1
    assert fixture_auth[0]["target_app"] == "workspace"
    assert parse_qs(urlsplit(fixture_auth[0]["target_url"]).query) == {
        "view": ["calculator"], "calc": [ID], "single": ["1"]}
    tab = open_workspace(view="calculator", single="1", calc=ID, launch="fixture_ticket").run()
    assert not tab.exception
    assert tab.session_state["hwcalc_open"] == NAME
    assert not tab.sidebar.button
    assert "launch" not in tab.query_params
    assert original.session_state["other_workspace_draft"] == "unchanged"
    assert original.session_state["hwarang_auth"]["refresh_token"] == "fixture_refresh"


@pytest.mark.parametrize("word", ["상령일", "비상자금"])
def test_workspace_search_intent_keeps_calculator_address(fixture_auth, word):
    app = open_workspace(identity())
    app.session_state["active_app"] = "quick_calculators"
    [(_, mode)] = _matches(word, {"quick_calculators"})
    app.session_state["hw.ui.target_mode"] = {"page": "quick_calculators", "mode": mode}
    app.run()
    assert not app.exception
    assert app.query_params["view"] == ["calculator"]
    assert app.session_state["hwcalc_catalog_query"] == word
    assert not fixture_auth


def test_catalog_category_and_return_keep_or_clear_only_calc_route(fixture_auth):
    app = open_workspace(identity(), view="calculator").run()
    app.button(key="calc_sidebar_group_0").click().run()
    assert not app.exception
    assert app.query_params["view"] == ["calculator"]
    app.button(key="hw_calc_workspace_home").click().run()
    assert not app.exception
    assert "view" not in app.query_params
    assert app.session_state["active_app"] == "home"


def test_scope_does_not_change_other_external_apps():
    assert APP_BY_ID["quick_calculators"].external_app_key is None
    assert APP_BY_ID["sales_activity"].external_app_key == "calendar_url"
    assert APP_BY_ID["academy"].external_app_key == "academy_url"
