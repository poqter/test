"""Compatibility components backed by the single Signature theme."""
from __future__ import annotations

import html
from functools import lru_cache

import streamlit as st


def sidebar_pin() -> str:
    icon = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M8 3h8m-7 0v7l-4 4v2h14v-2l-4-4V3M12 16v6"/></svg>'
    return "".join(f'<button type="button" class="ws-pin ws-pin-{v}" title="{title}" aria-label="{title}">{icon}</button>'
                   for v,title in (("on","사이드바 고정"),("off","고정 해제 · 자동 펼침")))


def print_result_button() -> None:
    st.html("""<div class="ws-hardcopy"><span>마지막으로 계산한 결과를 인쇄하거나 PDF로 저장합니다.</span>
       <button type="button" class="ws-print-action"><svg width="18" height="18" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" fill="none"><path d="M6 9V3h12v6m0 9h3V9H3v9h3m0-4h12v7H6zM16 11.5h2"/></svg>결과 출력</button></div>""")


def _hide_host_manage_button() -> None:
    """Hide the Cloud management button in the same-origin host at any width."""
    import streamlit.components.v1 as components

    with st.container():
        st.html('<span class="hw-host-chrome-bridge"></span>')
        components.html("""
    <script>
    (() => {
      const id = "hw-cloud-manage-app-style";
      const css = '[data-testid="manage-app-button"] { display: none !important; } @media print {html,body,#root {background:#fff!important;background-image:none!important} iframe[title="streamlitApp"]{border:none!important;background:#fff!important}}';
      // Close only the native mobile drawer after choosing a destination.
      // A single delegated listener handles rerenders without a server callback.
      try {
        const app = window.parent.document;
        const host = app.defaultView;
        const active = app.documentElement;
        if (!active.hasAttribute("data-ws-drawer")) {
          active.setAttribute("data-ws-drawer", "4.5");
          const key = "hwarang.workspace.sidebar.pinned";
          function pin(value, persist) {
            active.toggleAttribute("data-ws-pinned",value);
            if (persist) try { host.localStorage.setItem(key,value?"yes":"no") } catch (_) {}
          }
          try { pin(host.localStorage.getItem(key)==="yes",false) } catch (_) {}
          const top = app.createElement("button");
          top.id="ws-page-top"; top.type="button"; top.title="맨 위로";
          top.setAttribute("aria-label","맨 위로"); top.textContent="↑";
          top.hidden=true; app.body.appendChild(top);
          const main=()=>app.querySelector('[data-testid="stMain"]');
          app.addEventListener("scroll",e=>{
            if(e.target===main()) top.hidden=e.target.scrollTop<640;
          },{capture:true,passive:true});
          top.addEventListener("click",()=>main()?.scrollTo({top:0,behavior:host.matchMedia("(prefers-reduced-motion:reduce)").matches?"instant":"smooth"}));
          app.addEventListener("keydown",e=>{
            if(e.isComposing||e.altKey||e.defaultPrevented||app.querySelector('[role="dialog"]')) return;
            const editable=e.target.closest?.("input,textarea,select,[contenteditable=true]");
            if(e.key==="Escape" && editable?.closest(".st-key-home_insurer_search,.st-key-sig_nav_search")) {
              editable.blur();return;
            }
            if((e.key==="/"&&!editable&&!e.ctrlKey&&!e.metaKey)||((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k")){
              const field=app.querySelector(".st-key-home_insurer_search input")||app.querySelector(".st-key-sig_nav_search input");
              if(field&&field.getClientRects().length){e.preventDefault();field.focus();field.select()}
            }
          });
          app.addEventListener("click", event => {
            const button = event.target.closest?.("button");
            if (button?.matches(".ws-pin")) {
              pin(button.classList.contains("ws-pin-on"),true);
              if(event.detail===0) app.querySelector(".ws-pin:not([hidden])"+(active.hasAttribute("data-ws-pinned")?".ws-pin-off":".ws-pin-on"))?.focus();
              return;
            }
            if(button?.matches(".ws-print-action")){
              if(app.querySelector(".st-key-ds_report,.rn-print-head")) host.print();
              return;
            }
            const side = button?.closest('[data-testid="stSidebar"][aria-expanded="true"]');
            if (!side || !host.matchMedia("(max-width: 767px)").matches) return;
            if (!side.querySelector(".st-key-hw_sidebar_header,.st-key-ws_admin_nav")) return;
            if (!button.closest('[class*="st-key-v2_nav_"],[class*="st-key-hw_admin_nav_"],.st-key-hw_open_admin_center,.st-key-hw_admin_exit,.st-key-hw_sidebar_analyzer,.st-key-hw_sidebar_silson_estimate,.st-key-hw_sidebar_briefing,.st-key-hw_my_account,.st-key-sig_usage,.st-key-sig_update')) return;
            side.querySelector('[data-testid="stSidebarCollapseButton"] button')?.click();
          });
        }
      } catch (_) { /* Native open/close remains available. */ }
      let target = window.parent;
      for (let depth = 0; depth < 4; depth++) {
        try {
          const doc = target.document;
          if (!doc.getElementById(id)) {
            const style = doc.createElement("style");
            style.id = id;
            style.textContent = css;
            doc.head.appendChild(style);
          }
          if (target === target.parent) break;
          target = target.parent;
        } catch (_) {
          break; // Never attempt to cross a browser origin boundary.
        }
      }
    })();
    </script>
    """, height=0, scrolling=False)



@lru_cache(maxsize=1)
def _shared_styles() -> str:
    """One stable style payload per run. No session or customer data."""
    from modules.shared.signature_theme import CSS as signature
    from modules.shared.task_theme import CSS as task
    from modules.shared.input_states import BASE_CSS
    from modules.shared.design_tokens import CONTROL_CSS

    return "<style>" + "\n".join((signature, task, BASE_CSS, CONTROL_CSS)) + "</style>"


def inject_global_styles() -> None:
    _hide_host_manage_button()
    st.html(_shared_styles())


_PAGE_PATHS = {
    "consultation": "M4 3h16v13H9l-5 5z M8 8h8 M8 12h5",
    "analysis": "M12 2 3 6v6q1 7 9 10 8-3 9-10V6Z M8 12l3 3 5-6",
    "medical": "M3 6h18v15H3z M9 6V3h6v3 M9 13h6m-3-3v6",
    "compare": "M3 19h18M5 16V9h4v7m2 0V4h4v12m2 0v-5h3v5",
    "remodeling": "M15 5l4 4M6 18l3-.5L21 6l-4-4L5 14z M12 4H3v17h17v-9",
    "official": "M3 7l9-5 9 5z M3 21h18M5 18h14M6 10v5m6-5v5m6-5v5",
    "performance": "M7 3h10v6a5 5 0 0 1-10 0z M7 5H3v2q0 5 5 5m9-7h4v2q0 5-5 5 M12 14v6m-5 1h10",
    "calculator": "M5 2h14v20H5zM8 6h8M9 11h.1m5.9 0h.1M9 16h.1m5.9 0h.1",
    "tool": "M5 3h14v18H5z M9 8h6M9 12h6M9 16h3",
}


def _page_symbol() -> str:
    from modules.shell.app_registry import APP_BY_ID
    spec = APP_BY_ID.get(st.session_state.get("active_app"))
    path = _PAGE_PATHS.get(getattr(spec, "icon_key", ""), _PAGE_PATHS["tool"])
    return f'<svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true"><path d="{path}"/></svg>'


def page_header(category: str, title: str, description: str, icon: str) -> None:
    from modules.shared.clean_design import apply_clean_design
    apply_clean_design()
    category = {
        '상담·제안서': '고객 상담', '보험자료 분석': '고객 상담',
        '고객 전달자료': '고객 상담', '재무·보험 계산': '보험 비교 · 계산',
        '종합 계산기 센터 (88개)': '보험 비교 · 계산', '교육·체크리스트': '자료 · 교육',
        '원수사·공식정보': '자료 · 교육', '실적·수수료': '실적 관리',
    }.get(category, category)
    if st.session_state.get("hw_workspace_design"):
        symbol = _page_symbol()
    else:
        icons = {'RM':'🔄','QC':'🧮','CH':'💬','CB':'📊','CM':'📄','CG':'📋','DS':'💰','RN':'🛡️','IT':'🏛️','CV':'🏆','SU':'☀️','MR':'📈','CC':'🧾','IP':'🌐','ED':'📚','▤':'🛡️'}
        symbol = html.escape(icons.get(icon, icon))
    st.markdown(
        f'''<div class="hw-page-head"><div class="hw-page-icon" aria-hidden="true">{symbol}</div>
        <div class="hw-page-copy"><div class="hw-breadcrumb">화랑 WORKSPACE / {html.escape(category)}</div>
        <div class="hw-page-title" role="heading" aria-level="1">{html.escape(title)}</div><div class="hw-page-desc">{html.escape(description)}</div></div></div>''',
        unsafe_allow_html=True,
    )

    # Workflow help is available from the compact page toolbar.


def workflow_steps(labels: list[str], key: str) -> str:
    """Consistent, session-preserving step selector for document workflows."""
    pending = st.session_state.pop(key + '_pending', None)
    current = pending or st.session_state.get(key, labels[0])
    st.session_state[key] = current if current in labels else labels[0]
    with st.container(key='hw_steps_' + key):
        return st.radio('작성 순서', labels, horizontal=True, key=key)


def workflow_button(label: str, step: str, key: str, *, primary=False):
    if st.button(label, key=key + '_go_' + step,
                 type='primary' if primary else 'secondary', use_container_width=True):
        st.session_state[key + '_pending'] = step
        from modules.shared.refresh import refresh_current
        refresh_current()


def tool_guide(title: str, introduction: str, steps: list[tuple[str, str]], criteria: str = "", caution: str = "") -> None:
    with st.popover("사용 방법 · 기준", icon=":material/help_outline:"):
        st.markdown("**"+title+"**")
        st.markdown(f'<div class="hw-guide-intro">{html.escape(introduction)}</div>', unsafe_allow_html=True)
        if steps:
            cards = "".join(
                f'<div class="hw-guide-step"><span class="hw-guide-number">{index:02d}</span>'
                f'<div class="hw-guide-copy"><b>{html.escape(step_title)}</b><span>{html.escape(step_description)}</span></div></div>'
                for index, (step_title, step_description) in enumerate(steps, 1)
            )
            st.markdown(f'<div class="hw-guide-label">사용 순서</div><div class="hw-guide-steps">{cards}</div>', unsafe_allow_html=True)
        if criteria:
            st.markdown('<div class="hw-guide-label">계산·판정 기준</div>', unsafe_allow_html=True)
            st.markdown(criteria)
        if caution:
            st.markdown('<div class="hw-guide-label">확인사항</div>', unsafe_allow_html=True)
            st.markdown(caution)


def page_footer(tool_name: str, version: str, updated: str = "2026.08.22") -> None:
    with st.expander('도구 정보'):
        st.caption(f'{tool_name} · v{version.lstrip("v")} · 업데이트 {updated}')


def section_intro(label: str, title: str, description: str = "") -> None:
    desc = f'<div class="hw-section-desc">{html.escape(description)}</div>' if description else ""
    st.markdown(
        f'<div class="hw-section-head"><div class="hw-section-label">{html.escape(label)}</div>'
        f'<div class="hw-section-title">{html.escape(title)}</div>{desc}</div>',
        unsafe_allow_html=True,
    )
