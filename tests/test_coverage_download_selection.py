from unittest.mock import Mock
from modules.consultation import coverage_downloads as reports


def test_only_selected_report_is_built_and_cached_for_current_account(monkeypatch):
    ui = Mock()
    ui.session_state = {"login_profile": {"id": "first", "display_name": "담당자"}}
    ui.button.return_value = False
    brief = Mock(return_value=b"brief")
    signature = Mock(return_value=b"signature")
    monkeypatch.setattr(reports, "st", ui)
    monkeypatch.setattr(reports, "brief_pdf", brief)
    monkeypatch.setattr(reports, "build_signature", signature)
    data = {"customer_name": "가상", "kb": {}}
    reports._render_reports(data, "source", [])
    brief.assert_not_called()
    signature.assert_not_called()
    ui.button.side_effect = lambda title, **kwargs: title.startswith("고객용")
    for _ in range(2):
        reports._render_reports(data, "source", [])
    brief.assert_called_once_with(data)
    signature.assert_not_called()
    ui.session_state["login_profile"]["id"] = "second"
    ui.button.side_effect = None
    reports._render_reports(data, "source", [])
    assert ui.session_state["analyzer_report_files"] == {}
