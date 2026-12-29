"""Exchange a user click for one launch reply during the authorized render."""
from pathlib import Path
import re

import streamlit as st
import streamlit.components.v1 as components

_component = components.declare_component("hwarang_one_click_launch", path=str(Path(__file__).with_name("launch_frontend")))


def launch_button(label, *, key, issue_url, disabled=False, primary=False, card=None):
    # Streamlit supplies the keyed request in session state before rendering.
    # Evaluate it here, *after* the normal session/permission checks. Reading it
    # from the component return value would require a second full app rerun.
    request = st.session_state.get(key)
    nonce = str(request.get("nonce") or "") if isinstance(request, dict) else ""
    response_key = "hw.launch_response." + key
    response = st.session_state.get(response_key)
    if not disabled and re.fullmatch(r"[a-f0-9-]{36}", nonce) and (response or {}).get("nonce") != nonce:
        url = issue_url()
        response = {"nonce": nonce, "url": url,
                    "error": "앱을 연결하지 못했습니다. 권한·연결 설정을 확인한 뒤 다시 눌러 주세요." if not url else ""}
        st.session_state[response_key] = response
    _component(label=label, disabled=disabled, primary=primary,
               response=None if disabled else response, card=card,
               workspace_design=bool(st.session_state.get("hw_workspace_design")), key=key, default=None)
