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
    ui.button.assert_not_called()
    buttons = {call.args[0]: call.kwargs["data"] for call in ui.download_button.call_args_list}
    assert set(buttons) == {"화랑 보장분석 PDF 다운로드", "고객용 보장 브리핑 PDF 다운로드"}
    download = buttons["고객용 보장 브리핑 PDF 다운로드"]
    assert download() == download() == b"brief"
    brief.assert_called_once_with(data)
    signature.assert_not_called()
    ui.session_state["login_profile"]["id"] = "second"
    reports._render_reports(data, "source", [])
    assert ui.download_button.call_args.kwargs["data"]() == b"brief"
    assert brief.call_count == 2
