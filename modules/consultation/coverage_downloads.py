"""Prepare each export independently and retain successful files across retries."""

from datetime import timedelta
import re

import streamlit as st
from modules.shared.local_time import now_kst
from modules.shared.error_reporting import record_error
from modules.consultation.analyzer_exports import build_analysis_from_data
from modules.consultation.coverage_signature import build_signature
from modules.consultation.coverage_visual_brief import brief_pdf


def _pdf_download(title, customer_name, data):
    customer = re.sub(r'[\\/:*?"<>|]+', "_", str(customer_name or "").strip()) or "OOO"
    filename = f"{customer}_{title.removeprefix('고객용 ')}_{now_kst():%Y%m%d}.pdf"
    st.download_button(title + " PDF 다운로드", data=data, file_name=filename,
                       mime="application/pdf", on_click="ignore", use_container_width=True)


def render_reports(parsed, signature, selected_labels, result, cover_profile=None):
    now = now_kst()
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

    @st.fragment(run_every=midnight - now)
    def dated_downloads():
        if now_kst().date() != now.date():
            st.rerun()
        _render_reports(parsed, signature, selected_labels, result, cover_profile)

    dated_downloads()


def _render_reports(parsed, signature, selected_labels, result, cover_profile=None):
    profile = st.session_state.get("login_profile") or {}
    token = (signature, now_kst().date(), profile.get("id"), profile.get("display_name"), profile.get("position_name"))
    if st.session_state.get("analyzer_reports_token") != token:
        st.session_state["analyzer_reports_token"] = token
        st.session_state["analyzer_report_files"] = {}
    files = st.session_state["analyzer_report_files"]
    failed = files.setdefault("_failed", {})

    def workbook():
        if "bytes" in result:  # A caller may already have the completed workbook.
            return result["bytes"], result["filename"]
        return build_analysis_from_data(parsed, selected_labels)[:2]

    builders = {"결과 엑셀": workbook}
    if "kb" in parsed:
        staff = profile if cover_profile is None else cover_profile
        cover_key = (staff.get("display_name"), staff.get("position_name"))
        if files.get("_cover") != cover_key:
            files["_cover"] = cover_key
            files.pop("화랑 보장분석 PDF", None)
            failed.pop("화랑 보장분석 PDF", None)
        builders["화랑 보장분석 PDF"] = lambda: build_signature(parsed, staff, selected_labels)
    builders["고객용 보장 브리핑 PDF"] = lambda: brief_pdf(parsed)

    for title, build in builders.items():
        if title in files or title in failed:
            continue
        try:
            with st.spinner(title + " 생성 중…"):
                files[title] = build()
        except Exception as exc:
            component = "analyzer.export" if title == "결과 엑셀" else "analyzer.report"
            failed[title] = record_error(exc, component)

    if not failed:
        st.success("보장 분석이 완료되었습니다.")
    for title in builders:
        if title in failed:
            st.error(f"{title} 생성에 실패했습니다. 오류 번호 {failed[title]}")
            st.button(title + " 다시 만들기", key="analyzer_retry_" + title,
                      on_click=failed.pop, args=(title, None))
        elif title == "결과 엑셀":
            data, filename = files[title]
            st.download_button(
                "결과 엑셀 다운로드", data=data, file_name=filename,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                on_click="ignore", type="primary", use_container_width=True, key="analyzer_v2_download",
            )
        else:
            _pdf_download(title.removesuffix(" PDF"), parsed["customer_name"], files[title])
