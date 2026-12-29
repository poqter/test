"""An authorized synthetic session, with no database or customer files."""
from pathlib import Path
import sys

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modules.consultation.product_comparison import run
from modules.shell.navigation import allowed_ids

st.set_page_config(layout="wide")
st.session_state.update(
    password_correct=True, login_user="Basic", hw_platform_session_id="local-fixture",
    hwarang_auth={"profile": {"id": "fixture", "is_active": True}},
    hw_app_access={"workspace": True}, hw_feature_permissions=[],
)
assert "product_compare" not in allowed_ids("Basic")
st.session_state.hw_feature_permissions = ["workspace.menu_product_compare"]
assert "product_compare" in allowed_ids("Basic")
run()
