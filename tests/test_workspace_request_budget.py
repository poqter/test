"""Public summaries may coalesce. Access decisions and private payloads must stay separate."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from modules.briefing.repository import BriefingRepository, BriefingRepositoryError
from modules.calculators.rule_metadata import reference_label, year_warning, insurance_estimates
from modules.shared.hwarang_auth import HwarangAuthService, HwarangAuthError, SupabaseConfig
from modules.shell import home_briefing as home


def test_event_request_budget_and_failure():
    repo = BriefingRepository("https://example.invalid", "fake")
    def batch(*args, json):
        return {r["event"]["event_key"]: "uuid" for r in json["p_items"]}
    repo._request = Mock(side_effect=batch)
    items = [{"event":{"event_key":str(i % 320)}} for i in range(455)]
    assert repo.save_event_batch([]) == {}
    ids = repo.save_event_batch(items)
    assert len(ids) == 320
    assert [len(r.kwargs["json"]["p_items"]) for r in repo._request.call_args_list] == [50]*9 + [5]
    repo._request = Mock(return_value={})
    with pytest.raises(BriefingRepositoryError):
        repo.save_event_batch(items)
    assert repo._request.call_count == 1


def test_published_results_and_share_policy():
    repo = BriefingRepository("https://example.invalid", "fake")
    day = "2026-12-28"
    def edition(code):
        return dict(briefing=dict(profile_code=code, briefing_date=day),
                    revision=dict(publication_status="published", validation_status="ok",
                                  coverage_status="healthy", external_share_allowed=True,
                                  external_qa_passed=True),
                    snapshot=dict(qa_payload=dict(internal_body_ready=True, public_body_ready=True)))
    rows = [edition(c) for c in ("MARKET","NEWS","INSURANCE")]
    repo._request = Mock(return_value=rows)
    assert len(repo.published_editions("staff")) == 3
    assert repo._request.call_count == 1
    assert repo.preferred_share_day() == day
    rows[0]["revision"]["external_share_allowed"] = False
    rows[1]["snapshot"]["qa_payload"]["internal_body_ready"] = False
    assert list(repo.published_editions("share", day)) == ["INSURANCE"]
    rows[2]["revision"]["publication_status"] = "hidden"
    assert not repo.published_editions("share", day)
    assert not repo.published_editions("share", "2026-12-27")
    assert len(repo.published_editions("staff")) == 2


def test_home_shared_work_and_failure_recovery(monkeypatch):
    config = SimpleNamespace(url="https://example.invalid", secret_key="fake")
    home.invalidate()
    clock = [0]
    monkeypatch.setattr(home, "monotonic", lambda: clock[0])
    load = Mock(side_effect=[("ok", "today"), RuntimeError(), ("ok", "new")])
    monkeypatch.setattr(home, "_load", load)
    barrier = Barrier(20, timeout=10)
    def read(_):
        barrier.wait()
        return home.summary_job(config).result(timeout=5)
    try:
        with ThreadPoolExecutor(max_workers=20) as pool:
            assert list(pool.map(read, range(20))) == [("ok","today")]*20
        assert load.call_count == 1
        clock[0] = 31
        with pytest.raises(RuntimeError):
            home.summary_job(config).result(timeout=5)
        clock[0] += 4
        assert home.summary_job(config).result(timeout=5) == ("ok","new")
        assert load.call_count == 3
    finally:
        home.invalidate()


def test_access_recheck_is_one_call_and_fails_closed(monkeypatch):
    auth = HwarangAuthService(SupabaseConfig("https://example.invalid", "public", "fake"))
    now = [10000]
    monkeypatch.setattr("modules.shared.hwarang_auth.time.time",lambda: now[0])
    initial = dict(profile={"id":"synthetic"},authenticated_at=2000,profile_checked_at=9000)
    row = dict(user_id="synthetic", credentials_changed_at=None, is_active=True,
               app_access={"workspace":True}, feature_permissions=["sample"])
    auth._request = Mock(return_value=row)
    updated = auth.refresh(initial)
    assert updated["feature_permissions"] == ["sample"]
    assert not updated["app_access"]["academy"]
    now[0] += 59
    auth.refresh(updated)
    assert auth._request.call_count == 1
    now[0] += 1
    for invalid in [None, {}, dict(row, user_id="other"), dict(row, is_active=False),
                    dict(row,app_access={}),dict(row,credentials_changed_at="2026-12-28T12:00:00Z")]:
        auth._request = Mock(return_value=invalid)
        with pytest.raises(HwarangAuthError):
            auth.refresh(updated)
        assert auth._request.call_count == 1


def test_frozen_calculator_year_and_new_assessment_bases():
    name = "4대보험계산기"
    assert reference_label(name) == "2026년 기준"
    assert not year_warning(name, date(2026,12,31))
    assert "2027" in year_warning(name, date(2027,1,1))
    assert not reference_label("unknown")
    assert insurance_estimates(3_000_000, 3_000_000) == (300000,215700,29982)


def test_demo_analyzer_generates_anonymous_workbook_then_clears(monkeypatch):
    from io import BytesIO
    from openpyxl import load_workbook
    from streamlit.testing.v1 import AppTest
    from modules.consultation import analyzer_preferences
    remote = Mock(side_effect=AssertionError("Practice must not fetch or update a real profile"))
    monkeypatch.setattr(analyzer_preferences, "request", remote)
    app = AppTest.from_string("""
import streamlit as st
from modules.consultation.analyzer import run
st.session_state["hwarang_auth"] = {"access_token":"fixture","profile":{"id":"synthetic"}}
run()
""", default_timeout=30).run()
    app.toggle(key="analyzer_practice").set_value(True).run()
    assert not app.exception
    assert app.session_state["analyzer_v2_result"]["customer_name"] == "가상고객"
    data, filename = app.session_state["analyzer_report_files"]["결과 엑셀"]
    with BytesIO(data) as stream:
        workbook = load_workbook(stream, read_only=True)
        assert workbook.sheetnames
        workbook.close()
    app.toggle(key="analyzer_practice").set_value(False).run()
    assert not app.exception
    assert "analyzer_v2_result" not in app.session_state
    assert "analyzer_report_files" not in app.session_state
    remote.assert_not_called()


def test_remembered_device_check_requests_only_owner(monkeypatch):
    from modules.activity import device
    auth = Mock()
    auth._request.return_value = [{"owner": "owner"}]
    state = dict(device_handle="h"*54, password_correct=True, login_profile={"id":"owner"})
    monkeypatch.setattr(device, "st", SimpleNamespace(session_state=state))
    authenticate = Mock()
    device.synchronize(auth, authenticate)
    params = auth._request.call_args.kwargs["params"]
    assert params["select"] == "owner" and params["owner"] == "eq.owner"
    assert "expires_at" in params and "digest" in params
    authenticate.assert_not_called()
