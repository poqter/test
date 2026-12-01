from unittest.mock import MagicMock, Mock
from modules.consultation import coverage_downloads as reports


def test_kb_outputs_are_ready_before_first_download_and_cached_for_current_account(monkeypatch):
    ui = MagicMock()
    ui.session_state = {"login_profile": {"id": "first", "display_name": "담당자"}}
    ui.button.return_value = False
    brief = Mock(return_value=b"brief")
    signature = Mock(return_value=b"signature")
    monkeypatch.setattr(reports, "st", ui)
    monkeypatch.setattr(reports, "brief_pdf", brief)
    monkeypatch.setattr(reports, "build_signature", signature)
    data = {"customer_name": "가상", "kb": {}}
    result = {"bytes": b"excel", "filename": "result.xlsx"}
    def check_ready(*args, **kwargs):
        assert brief.called and signature.called
        assert isinstance(kwargs["data"], bytes)
    ui.download_button.side_effect = check_ready
    for _ in range(2):
        reports._render_reports(data, "source", [], result)
    brief.assert_called_once_with(data)
    signature.assert_called_once()
    buttons = {call.args[0]: call.kwargs["data"] for call in ui.download_button.call_args_list}
    assert buttons == {"결과 엑셀 다운로드": b"excel", "화랑 보장분석 PDF 다운로드": b"signature",
                       "고객용 보장 브리핑 PDF 다운로드": b"brief"}
    ui.session_state["login_profile"]["id"] = "second"
    reports._render_reports(data, "source", [], result)
    assert brief.call_count == signature.call_count == 2
