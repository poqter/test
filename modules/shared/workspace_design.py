"""Reversible web-only design layer; never used by PDF/Excel generators."""
from functools import lru_cache
from pathlib import Path
import streamlit as st

@lru_cache(maxsize=1)
def stylesheet():
    root = Path(__file__).parent
    face = "@font-face{font-family:'HW LINE Seed';src:url('./app/static/LINESeedKR-Bd.woff2') format('woff2');font-weight:100 900;font-style:normal;font-display:block;}"
    base = root.joinpath('workspace_design.css').read_text(encoding='utf-8')
    shell = (root.parent / 'shell' / 'workspace_shell.css').read_text(encoding='utf-8')
    return face + base + '\n' + shell

def apply_workspace_design():
    st.session_state["hw_workspace_design"] = True
    st.markdown('<link rel="preload" href="./app/static/LINESeedKR-Bd.woff2" as="font" type="font/woff2" crossorigin>\n\n<style>' + stylesheet() + '</style><span class="hw-design-2026" aria-hidden="true"></span>', unsafe_allow_html=True)
