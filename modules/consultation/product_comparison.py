"""Serve the local-only comparison UI under the existing customer materials permission."""
import hashlib
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

# Register the existing local PDF, JSZip and OCR assets only on this route.
from modules.consultation import silson_estimate  # noqa: F401

_component = components.declare_component(
    "hwarang_product_compare", path=str(Path(__file__).with_name("product_compare"))
)


def run() -> None:
    from modules.shell.navigation import allowed_ids

    state = st.session_state
    profile = (state.get("hwarang_auth") or {}).get("profile") or {}
    if not (
        state.get("password_correct")
        and profile.get("id") and profile.get("is_active")
        and (state.get("hw_app_access") or {}).get("workspace")
        and "workspace.customer_materials" in (state.get("hw_feature_permissions") or ())
        and "product_compare" in allowed_ids(state.get("login_user"))
    ):
        st.error("상품자료 비교 이용 권한을 확인해 주세요.")
        return
    scope = repr((state.get("hw_platform_session_id"), profile["id"], state.get("login_user")))
    key = "product_compare_" + hashlib.sha256(scope.encode()).hexdigest()[:20]
    # Stable across logins for this account. No profile fields or session ID in
    # the browser's storage keys. The widget itself still resets every session.
    namespace = f"hwarang/product-comparison/v1/{profile['id']}"
    rule_scope = hashlib.sha256(namespace.encode()).hexdigest()
    _component(key=key, default=None, rule_scope=rule_scope)
