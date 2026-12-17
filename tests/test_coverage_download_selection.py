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


def test_output_failure_and_retry_are_local_to_each_file(monkeypatch):
    labels = ["결과 엑셀", "화랑 보장분석 PDF", "고객용 보장 브리핑 PDF"]
    for failures in ({0}, {1}, {2}, {1, 2}, {0, 1, 2}):
        ui = MagicMock()
        ui.session_state = {}
        monkeypatch.setattr(reports, "st", ui)
        values = [(b"excel", "result.xlsx", "가상"), b"signature", b"brief"]
        mocks = []
        for i, name in enumerate(("build_analysis_from_data", "build_signature", "brief_pdf")):
            build = Mock(return_value=values[i])
            if i in failures:
                build.side_effect = RuntimeError("sensitive detail")
            mocks.append(build)
            monkeypatch.setattr(reports, name, build)
        def render():
            ui.reset_mock()
            reports._render_reports({"customer_name": "가상", "kb": {}}, "source", [], {})
            return {c.args[0] for c in ui.download_button.call_args_list}
        expected = {label + " 다운로드" for i, label in enumerate(labels) if i not in failures}
        assert render() == expected
        assert render() == expected
        assert ui.error.call_count == len(failures)
        assert "sensitive detail" not in str(ui.error.call_args_list)
        ui.success.assert_not_called()
        assert [m.call_count for m in mocks] == [1, 1, 1]
        for i in sorted(failures):
            retry = next(c for c in ui.button.call_args_list if c.args[0] == labels[i] + " 다시 만들기")
            retry.kwargs["on_click"](*retry.kwargs["args"])
            mocks[i].side_effect = None
            expected.add(labels[i] + " 다운로드")
            assert render() == expected
        ui.success.assert_called_once()
        assert [m.call_count for m in mocks] == [1 + int(i in failures) for i in range(3)]


def test_new_input_discards_previous_success_and_failure(monkeypatch):
    ui = MagicMock()
    ui.session_state = {}
    monkeypatch.setattr(reports, "st", ui)
    monkeypatch.setattr(reports, "build_analysis_from_data", Mock(side_effect=[
        (b"one", "one.xlsx", "가상"), (b"two", "two.xlsx", "가상")]))
    monkeypatch.setattr(reports, "brief_pdf", Mock(side_effect=[RuntimeError(), b"two-brief"]))
    data = {"customer_name": "가상"}
    reports._render_reports(data, "one", [], {})
    assert [c.kwargs["data"] for c in ui.download_button.call_args_list] == [b"one"]
    ui.reset_mock()
    reports._render_reports(data, "two", [], {})
    assert [c.kwargs["data"] for c in ui.download_button.call_args_list] == [b"two", b"two-brief"]
    ui.error.assert_not_called()


def test_edit_and_hide_cover_only_rebuild_signature(monkeypatch):
    ui = MagicMock()
    owner = {"id": "demo", "display_name": "본인", "position_name": "팀장"}
    ui.session_state = {"login_profile": dict(owner)}
    monkeypatch.setattr(reports, "st", ui)
    workbook = Mock(return_value=(b"book", "demo.xlsx", "가상"))
    brief = Mock(return_value=b"brief")
    signature = Mock(side_effect=[b"first", RuntimeError(), b"hidden", b"reset"])
    monkeypatch.setattr(reports, "build_analysis_from_data", workbook)
    monkeypatch.setattr(reports, "brief_pdf", brief)
    monkeypatch.setattr(reports, "build_signature", signature)

    def render(staff):
        ui.reset_mock()
        reports._render_reports({"customer_name": "가상", "kb": {}}, "input", [], {}, staff)
        return [call.kwargs["data"] for call in ui.download_button.call_args_list]

    assert render(owner) == [b"book", b"first", b"brief"]
    assert render({"display_name": "예시", "position_name": "FP"}) == [b"book", b"brief"]
    assert render({}) == [b"book", b"hidden", b"brief"]
    assert render({}) == [b"book", b"hidden", b"brief"]
    assert render(owner) == [b"book", b"reset", b"brief"]
    assert workbook.call_count == brief.call_count == 1
    assert signature.call_count == 4
    assert ui.session_state["login_profile"] == owner
