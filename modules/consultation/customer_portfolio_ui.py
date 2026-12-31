"""Session-scoped shared portfolio controls for both authorized entrypoints."""

import re

import streamlit as st

from modules.consultation.customer_portfolio import (
    SECTION_KEYS,
    SECTIONS,
    build_print_set,
)
from modules.consultation.signature_art import DEFAULT_DESIGN, DESIGNS, LENGTHS, WIDTHS
from modules.shared.error_reporting import record_error
from modules.shared.local_time import now_kst
from modules.shared.paths import PROJECT_ROOT
from modules.shared.runtime_cache import fingerprint


def _set_pages(prefix, allowed, enabled):
    for key in allowed:
        st.session_state[prefix + "page_" + key] = enabled


def _clear_prefix(prefix):
    for key in list(st.session_state):
        if isinstance(key, str) and key.startswith(prefix):
            st.session_state.pop(key, None)


def _select_design(prefix, design):
    st.session_state[prefix + "design"] = design


def _picker(prefix):
    choice = st.session_state.get(prefix + "design", DEFAULT_DESIGN)
    if choice not in DESIGNS:
        choice = DEFAULT_DESIGN
    st.markdown("#### 디자인 선택")
    st.caption(
        "겉표지에서 고른 문양이 속지와 측면 라벨에도 적용됩니다. 표지 위의 확대 버튼으로 크게 볼 수 있습니다."
    )
    # Scope layout to this picker so existing analyzer and shell columns are untouched.
    with st.container(key=prefix + "swatches"):
        st.html("""<style>
        :is(.st-key-cert_portfolio_swatches,.st-key-kb_portfolio_swatches) [data-testid="stImage"] img {
           border: 1px solid #dfe4e8; border-radius: 4px; box-shadow: 0 4px 12px #152e4510;
        }
        @media(max-width:760px) {
          :is(.st-key-cert_portfolio_swatches,.st-key-kb_portfolio_swatches) [data-testid="stHorizontalBlock"] {
             flex-wrap:wrap!important; gap:.85rem!important;
          }
          :is(.st-key-cert_portfolio_swatches,.st-key-kb_portfolio_swatches) [data-testid="stColumn"] {
             flex:1 1 calc(50% - 1rem)!important; min-width:0!important; width:calc(50% - 1rem)!important;
          }
        }</style>""")
        for col, (code, name) in zip(st.columns(4), DESIGNS.items()):
            col.image(str(PROJECT_ROOT / "assets" / "portfolio" / (code + ".png")), width="stretch")
            col.button(
                ("✓ " if choice == code else "") + code + " · " + name,
                key=prefix + "choose_" + code,
                type="primary" if choice == code else "secondary",
                width="stretch",
                on_click=_select_design,
                args=(prefix, code),
            )
    st.markdown("#### 측면 라벨")
    left, right = st.columns(2)
    width = left.selectbox("폭 (mm)", WIDTHS, index=WIDTHS.index(35), key=prefix + "width")
    length = right.selectbox("길이 (mm)", LENGTHS, index=LENGTHS.index(250), key=prefix + "length")
    st.caption("투명 포켓의 안쪽 치수에 맞춰 주세요. 겉표지와 라벨에는 고객명이 인쇄되지 않습니다.")
    return choice, width, length


def _restore_staff(prefix, staff):
    for k, v in (
        ("name", "display_name"),
        ("title", "position_name"),
        ("org", "organization"),
        ("phone", "phone"),
    ):
        st.session_state[prefix + k] = str(staff.get(v) or "")


def _controls(parsed, signature, staff, owner, prefix, *, common=False):
    allowed = tuple(k for k in SECTION_KEYS if not common or k not in ("contracts", "coverage"))
    if st.session_state.get(prefix + "owner") != owner:
        _clear_prefix(prefix)
        st.session_state[prefix + "owner"] = owner
        _restore_staff(prefix, staff)
        _set_pages(prefix, allowed, True)
    design, width, length = _picker(prefix)
    st.markdown("#### 담당자 정보")
    st.caption("수정한 내용은 출력본에만 반영됩니다.")
    a, b, c = st.columns([2, 2, 1])
    name = a.text_input("포트폴리오 담당자 이름", key=prefix + "name", max_chars=30)
    title = b.text_input(
        "포트폴리오 직책", key=prefix + "title", max_chars=30, placeholder="FP / 팀장 / 부지점장 등"
    )
    c.button("기본값 복원", key=prefix + "restore", on_click=_restore_staff, args=(prefix, staff), width="stretch")
    x, y = st.columns(2)
    org = x.text_input("소속 (선택)", key=prefix + "org", max_chars=80)
    phone = y.text_input(
        "연락처 (선택)", key=prefix + "phone", max_chars=40, placeholder="미입력 시 손글씨 기재란"
    )
    st.markdown("#### 속지 선택")
    st.radio(
        "편지 작성 방식", ["손글씨용 빈 편지지", "자동 작성 편지"], horizontal=True, key=prefix + "letter_mode"
    )
    handwritten = st.session_state[prefix + "letter_mode"] == "손글씨용 빈 편지지"
    l, r = st.columns(2)
    l.button(
        "속지 전체 선택", key=prefix + "all", on_click=_set_pages, args=(prefix, allowed, True), width="stretch"
    )
    r.button(
        "속지 전체 해제", key=prefix + "none", on_click=_set_pages, args=(prefix, allowed, False), width="stretch"
    )
    columns = st.columns(2)
    chosen = []
    for i, (key, label) in enumerate(SECTIONS):
        if key not in allowed:
            continue
        if columns[i % 2].checkbox(label, key=prefix + "page_" + key):
            chosen.append(key)
    st.caption(
        f"기본 속지 {len(chosen)} / {len(allowed)}장 선택 · 계약 또는 담보가 많으면 계속 페이지가 추가됩니다."
    )
    output_staff = {
        "display_name": name.strip(),
        "position_name": title.strip(),
        "organization": org.strip(),
        "phone": phone.strip(),
    }
    day = now_kst().date()

    token = fingerprint(
        "signature-4",
        signature,
        parsed.get("customer_name"),
        day,
        owner,
        output_staff,
        chosen,
        handwritten,
        design,
        width,
        length,
    )
    name = DESIGNS[design]
    if st.session_state.get(prefix + "artifact", {}).get("token") != token:
        st.session_state.pop(prefix + "artifact", None)
    label = "겉표지 · 속지 · 라벨 PDF 만들기" if chosen else "겉표지 · 라벨만 PDF 만들기"
    if st.button(label, type="primary", key=prefix + "generate", width="stretch"):
        try:
            with st.spinner(f"{name} 디자인으로 제작 중…"):
                files, pages = build_print_set(
                    parsed,
                    output_staff,
                    chosen,
                    as_of=day,
                    handwritten=handwritten,
                    design=design,
                    width=width,
                    length=length,
                )
            st.session_state[prefix + "artifact"] = {"token": token, "files": files, "pages": pages}
        except Exception as exc:  # noqa: BLE001 - never show raw customer data in the UI
            st.session_state.pop(prefix + "artifact", None)
            st.error(f"포트폴리오 생성에 실패했습니다. 오류 번호 {record_error(exc, 'analyzer.portfolio')}")
    artifact = st.session_state.get(prefix + "artifact")
    if artifact and artifact["token"] == token:
        filename = re.sub(r'[\\/:*?"<>|]+', "_", str(parsed.get("customer_name") or "공통")).strip()[:55] or "고객"
        pages = artifact["pages"]
        files = artifact["files"]
        dims = f"{width}x{length}mm"
        st.success(f"{name} · 겉표지 1장, 속지 {pages}장, 측면 라벨 1장")

        def download(col, key, label, stem):
            col.download_button(
                label,
                data=files[key],
                file_name=f"{stem}_{name}_{day:%Y%m%d}.pdf",
                mime="application/pdf",
                on_click="ignore",
                width="stretch",
                key=prefix + "file_" + key,
            )

        download(st, "all", f"전체 PDF 한 번에 받기 · {pages + 2}장", filename + "_증권전달_" + dims)
        cols = st.columns(3 if pages else 2)
        download(cols[0], "front", "겉표지 PDF", "파일철_겉표지")
        if pages:
            download(cols[1], "inserts", "속지 PDF", filename + "_보험관리_포트폴리오")
        download(cols[-1], "spine", "측면 라벨 PDF", "측면라벨_" + dims)
        st.caption("인쇄는 A4 단면 · 실제 크기 100%로 설정하세요. 라벨 아래 눈금이 5cm인지 확인한 뒤 재단하세요.")


@st.fragment
def render_portfolio(parsed, signature, cover_profile=None):
    profile = st.session_state.get("login_profile") or {}
    staff = profile if cover_profile is None else {**profile, **cover_profile}
    if cover_profile is not None and not cover_profile.get("display_name"):
        staff = cover_profile
    owner = (st.session_state.get("analyzer_active_upload"), profile.get("id"), fingerprint(cover_profile))
    with st.expander("고객 보험관리 포트폴리오 (A4 PDF)", expanded=False):
        _controls(parsed, signature, staff, owner, "kb_portfolio_")


def render_standalone_controls(parsed, signature, *, common=False, upload_id=None):
    profile = st.session_state.get("login_profile") or {}
    owner = (upload_id or signature, profile.get("id"), common)
    _controls(parsed, signature, profile, owner, "cert_portfolio_", common=common)
