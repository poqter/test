"""Workspace UI request paths, without a live backend."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


def test_launch_only_answers_a_new_valid_permitted_request(monkeypatch):
    from modules.shared import one_click_launch as launch

    state = {}
    render = Mock()
    issue = Mock(return_value="https://calendar.example.invalid/")
    monkeypatch.setattr(launch, "st", SimpleNamespace(session_state=state))
    monkeypatch.setattr(launch, "_component", render)

    def display(disabled=False):
        launch.launch_button("일정", key="calendar", issue_url=issue, disabled=disabled)
        return render.call_args.kwargs["response"]

    assert display() is None
    state["calendar"] = {"nonce": "invalid"}
    assert display() is None
    nonce = "db9ba5a1-5c27-4dbf-9f5f-d35cf7195e42"
    state["calendar"] = {"nonce": nonce}
    assert display(disabled=True) is None
    issue.assert_not_called()
    response = display()
    assert response["nonce"] == nonce and response["url"] == issue.return_value
    assert display() == response
    assert display(disabled=True) is None
    issue.assert_called_once_with()
    state["calendar"] = {"nonce": nonce[:-1] + "3"}
    issue.return_value = ""
    assert display()["error"]
    assert display()["error"] and issue.call_count == 2


@pytest.mark.parametrize("view, notify", [("", False), ("mobile-calendar", True)])
def test_device_initial_read_keeps_calendar_wait_signal(monkeypatch, view, notify):
    from modules.activity import device

    state = {}
    bridge = Mock(return_value=None)
    auth = Mock()
    monkeypatch.setattr(device, "st", SimpleNamespace(session_state=state, query_params={"view": view}))
    monkeypatch.setattr(device, "_bridge", bridge)
    device.synchronize(auth, Mock())
    assert bridge.call_args.kwargs["notify_empty"] is notify
    assert bridge.call_args.kwargs["action"] == "read"
    assert state["device_check_pending"]
    auth._request.assert_not_called()


@pytest.mark.parametrize("action", ["store", "clear"])
def test_device_write_always_waits_for_acknowledgement(monkeypatch, action):
    from modules.activity import device

    state = {"device_action": action, "password_correct": True, "device_handle": "dummy"}
    bridge = Mock(return_value=None)
    monkeypatch.setattr(device, "st", SimpleNamespace(session_state=state, query_params={}))
    monkeypatch.setattr(device, "_bridge", bridge)
    device.synchronize(Mock(), Mock())
    assert state["device_action"] == action
    assert bridge.call_args.kwargs["token"] == ("dummy" if action == "store" else "")
    bridge.return_value = {"action": action, "token": "dummy"}
    device.synchronize(Mock(), Mock())
    assert "device_action" not in state
