"""A read-only directory and a single guarded, atomic write per confirmed batch."""
from __future__ import annotations

import hashlib
from pathlib import Path
from uuid import uuid4

import streamlit as st
import streamlit.components.v1 as components

from modules.shell.app_registry import APP_BY_ID
from .hwarang_auth import HwarangAuthError
from .permissions import REVIEW_PERMISSION, WORKSPACE_MENUS
from .organization import permitted_tools

_COMPONENT = components.declare_component("hw_menu_grid45", path=str(Path(__file__).with_name("access_grid")))
_EDITABLE = frozenset(WORKSPACE_MENUS.values()) - {REVIEW_PERMISSION}


def columns():
    visible = set(permitted_tools(list(WORKSPACE_MENUS)))
    return [dict(id=i, code=k, title=APP_BY_ID[i].label, locked=k == REVIEW_PERMISSION, enabled=i in visible)
            for i, k in WORKSPACE_MENUS.items()]


def checked_changes(rows, users):
    """Restrict the client to cells and prior values in its own directory response."""
    if not isinstance(rows, list) or not 1 <= len(rows) <= min(500, len(users)):
        raise ValueError
    known = {u["uid"]: set(u["permissions"]) for u in users}
    seen = set()
    count = 0
    for row in rows:
        if not isinstance(row, dict) or set(row) - {"uid", "before", "after", "revertId"}:
            raise ValueError
        uid, old, new = row.get("uid"), row.get("before"), row.get("after")
        if not isinstance(uid, str) or uid not in known or uid in seen:
            raise ValueError
        if not isinstance(old, dict) or not isinstance(new, dict) or not old or old.keys() != new.keys():
            raise ValueError
        if not old.keys() <= _EDITABLE or any(old[k] is not (k in known[uid]) or new[k] is not (k not in known[uid]) for k in old):
            raise ValueError
        if "revertId" in row and (not isinstance(row["revertId"], str) or len(row["revertId"]) > 70):
            raise ValueError
        seen.add(uid)
        count += len(old)
    return count


def render_grid(auth, actor):
    # _require_actor has just rechecked this session against the account service.
    state = st.session_state
    state_key = "hw_grid45_directory"
    scope = hashlib.sha256(actor.encode()).hexdigest()[:20]
    notice = state.pop("hw_grid45_notice", None)
    if notice:
        getattr(st, notice[0])(notice[1])
    cached = state.get(state_key)
    if not cached or cached[0] != actor:
        data = auth._request("POST", "/rest/v1/rpc/admin_workspace_directory45", admin=True, json={"p_actor": actor})
        if not isinstance(data, dict) or not isinstance(data.get("users"), list) or not isinstance(data.get("history"), list):
            raise HwarangAuthError("권한표를 열 수 없습니다. 잠시 후 다시 시도해 주세요.")
        cached = state[state_key] = (actor, uuid4().hex, data)
    _, token, data = cached
    event = _COMPONENT(directory=data, menus=columns(), scope=scope, token=token,
                       key="hw_access_grid_" + token, default=None)
    if not isinstance(event, dict) or event.get("token") != token:
        return
    if event.get("action") == "commit":
        try:
            rows = event.get("rows")
            changes = checked_changes(rows, data["users"])
            saved = auth._request("POST", "/rest/v1/rpc/admin_commit_menu_edits", admin=True,
                                  json={"p_actor": actor, "p_rows": rows})
            if saved != {"users": len(rows), "changes": changes}:
                raise ValueError
            state["hw_grid45_notice"] = ("success", f"{len(rows)}명 · 메뉴 권한 {changes}건을 저장했습니다.")
        except (ValueError, HwarangAuthError):
            state["hw_grid45_notice"] = ("warning", "저장 결과를 확인할 수 없습니다. 다른 관리자 변경이나 연결 상태를 확인하고 최신 권한표와 변경 이력을 대조해 주세요.")
    state.pop("hw_admin_read_cache_v1", None)
    state.pop(state_key, None)
    st.rerun()

