"""Shared task and home presentation; never changes business or permission rules."""
from pathlib import Path
from functools import lru_cache
import streamlit as st


@lru_cache(maxsize=1)
def _css():
    return Path(__file__).with_suffix('.css').read_text(encoding='utf-8')


def apply_clean_design():
    css = _css()
    st.markdown('<style>' + css + '</style><span class="hw-clean-design" aria-hidden="true"></span>', unsafe_allow_html=True)
