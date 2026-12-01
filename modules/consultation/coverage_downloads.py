"""Session-scoped PDF outputs, invalidated by source or staff changes."""

from datetime import timedelta
from functools import lru_cache
import re

import streamlit as st
from modules.shared.local_time import now_kst
from modules.consultation.coverage_signature import build_signature
from modules.consultation.coverage_visual_brief import brief_pdf


def _pdf_download(title, customer_name, data):
    customer = re.sub(r'[\\/:*?"<>|]+', "_", str(customer_name or "").strip()) or "OOO"
    filename = f"{customer}_{title.removeprefix('고객용 ')}_{now_kst():%Y%m%d}.pdf"
    st.download_button(title + " PDF 다운로드", data=data, file_name=filename,
                       mime="application/pdf", on_click="ignore", use_container_width=True)


def render_reports(parsed, signature, selected_labels, result):
    now = now_kst()
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

    @st.fragment(run_every=midnight - now)
    def dated_downloads():
        if now_kst().date() != now.date():
            st.rerun()
        _render_reports(parsed, signature, selected_labels, result)

    dated_downloads()


def _render_reports(parsed, signature, selected_labels, result):
    profile = st.session_state.get("login_profile") or {}
    token = (signature, profile.get("id"), profile.get("display_name"), profile.get("position_name"))
    if st.session_state.get("analyzer_reports_token") != token:
        st.session_state["analyzer_reports_token"] = token
        st.session_state["analyzer_report_files"] = {}
    files = st.session_state["analyzer_report_files"]
    builders = {"고객용 보장 브리핑": lambda: brief_pdf(parsed)}
    if "kb" in parsed:
        builders = {
            "화랑 보장분석": lambda: build_signature(parsed, profile, selected_labels),
            **builders,
        }
    if "kb" in parsed:
        try:
            for title, build in builders.items():
                if title not in files:
                    with st.spinner(title + " PDF를 만들고 있습니다..."):
                        files[title] = build()
        except Exception as exc:
            from modules.shared.error_reporting import record_error, user_message

            st.error(title + " PDF를 준비하지 못했습니다. " + user_message(record_error(exc, "analyzer.report")))
            st.button("파일 준비 다시 시도", key="analyzer_retry_reports")
            return

    st.download_button(
        "결과 엑셀 다운로드", data=result["bytes"], file_name=result["filename"],
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        on_click="ignore", type="primary", use_container_width=True, key="analyzer_v2_download",
    )
    for title, build in builders.items():
        if title not in files:
            files[title] = lru_cache(maxsize=1)(build)
        _pdf_download(title, parsed["customer_name"], files[title])
