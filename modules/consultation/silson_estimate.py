"""Browser-only receipt calculator, hosted in the authorized WORKSPACE route."""

import hashlib
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

# Register the existing static PDF renderer and its CMaps without rendering its UI.
from modules.resources import image_to_pdf  # noqa: F401

_component = components.declare_component(
    "hwarang_silson_local", path=str(Path(__file__).with_name("silson_local"))
)


def run() -> None:
    from modules.shell.navigation import allowed_ids

    if not st.session_state.get("password_correct") or "silson_estimate" not in allowed_ids(st.session_state.get("login_user")):
        st.error("실손 예상금 계산기 이용 권한을 확인해 주세요.")
        return
    scope = repr((st.session_state.get("hw_platform_session_id"), st.session_state.get("login_profile"), st.session_state.get("login_user")))
    key = "silson_local_" + hashlib.sha256(scope.encode()).hexdigest()[:20]
    _component(key=key, default=None)
