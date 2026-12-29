"""One account, one diff, one authorization transaction."""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json

from .permissions import LEGACY_WORKSPACE_GROUPS, REVIEW_PERMISSION
import streamlit as st
from .hwarang_auth import HwarangAuthError

APPS = {"workspace": "WORKSPACE", "calculator": "종합 계산기", "academy": "ACADEMY · CBT"}
READER = "workspace.contract_image_excel"
PUBLISH = "workspace.briefing_manage"
DISPLAY = {READER: "이관 DB정리", PUBLISH: "브리핑 작성·수정·공개",
           "academy.assessment": "보험시험 응시", "workspace.performance_management": "매니저 업적 환산 · 수수료",
           "workspace.comparison_tools": "적금·단기납 / 갱신·비갱신 비교",
           "workspace.customer_materials": "상품자료 비교 · 고객 전달자료"}
HELP = {REVIEW_PERMISSION: "최고관리자 전용 검수 메뉴입니다. 일반 계정에는 부여할 수 없습니다.", READER: "이용을 제한하면 다음 이미지 묶음부터 처리할 수 없습니다.",
        PUBLISH: "이미 공개한 브리핑을 변경할 수 있는 권한입니다. 조회 권한과 별도로 관리합니다.",
        "workspace.customer_materials": "상품자료 비교, 고객용 비교표, 보험금 청구 가이드, 수술 검색, PDF·이미지 도구",
        "workspace.coverage_analysis": "보장 분석 도우미, 실손 세대 비교와 실손 예상금 계산기"}


def visible_permissions(refs):
    return [item for item in refs.get("permissions", []) if item.get("is_active", True) and item.get("permission_code") not in LEGACY_WORKSPACE_GROUPS
            and (item.get("app_code") in ("workspace", "calculator")
                 or item.get("permission_code") == "academy.assessment")]


def changed(before, after):
    return {key: val for key, val in after.items() if key in before and val != before[key]}


def render_access(auth, actor, uid, snapshot, refs):
    profile = snapshot["profile"]
    if not profile.get("is_active"):
        st.warning("계정이 비활성 상태입니다. 계정 관리에서 활성화한 뒤 권한을 변경할 수 있습니다.")
        return
    grants = set(snapshot.get("feature_permissions") or ())
    apps = snapshot.get("app_access") or {}
    superuser = profile.get("role") == "super_admin"
    rows = visible_permissions(refs)
    groups = defaultdict(list)
    values = {"app."+k: bool(apps.get(k)) for k in APPS}
    names = {"app."+k: label+" 접근" for k, label in APPS.items()}
    for row in rows:
        code = row["permission_code"]
        values[code] = code in grants
        names[code] = DISPLAY.get(code, row.get("display_name") or code)
        groups["editor" if code == PUBLISH else row["app_code"]].append(code)
    if READER not in values:
        st.error("기능 권한 목록을 모두 불러오지 못했습니다. 새로고침해 주세요.")
        return
    key = f"hw_access_{actor}_{uid}"
    rev = hashlib.sha256(json.dumps([values, superuser], sort_keys=True).encode()).hexdigest()[:16]
    last_rev = st.session_state.get("hw_access_form")
    st.session_state["hw_access_form"] = (key, rev)
    if st.session_state.pop(key+"_saved", False):
        st.success("변경한 권한을 저장했습니다.")
    elif last_rev and last_rev[0] == key and last_rev[1] != rev:
        st.warning("다른 곳에서 권한이 변경되어 최신 상태를 표시합니다. 변경할 항목을 다시 선택해 주세요.")
    if superuser:
        st.caption("최고관리자는 기본적으로 모든 기능에 접근합니다. 앱 접근과 이관 DB정리, 검수용 보고서는 개별 설정을 따릅니다.")
    st.caption("앱 접근을 끄면 하위 기능 설정은 유지됩니다. 최고관리자 전용 검수 화면과 조직별 데이터 조회 범위는 바뀌지 않습니다.")
    edited = {}
    with st.form(f"{key}_{rev}"):
        st.subheader("앱 접근")
        cols = st.columns(3)
        for col, app in zip(cols, APPS):
            k = "app."+app
            edited[k] = col.toggle(APPS[app], value=values[k], disabled=actor==uid and app=="workspace",
                                   key=f"{key}_{rev}_{k}")
        st.subheader("세부 기능 권한")
        for app, label in [*APPS.items(), ("editor", "브리핑 게시 관리")]:
            codes = groups[app]
            if not codes:
                continue
            suffix = " · 앱 꺼짐" if app in APPS and not values["app."+app] else ""
            with st.expander(f"{label}　{sum(values[k] for k in codes)} / {len(codes)} 허용{suffix}",
                             expanded=app=="workspace"):
                cols = st.columns(2 if len(codes)>1 else 1)
                for i, k in enumerate(codes):
                    edited[k] = cols[i % len(cols)].toggle(
                        names[k], value=values[k], key=f"{key}_{rev}_{k}",
                        disabled=(superuser and k not in (READER, REVIEW_PERMISSION)) or (not superuser and k==REVIEW_PERMISSION), help=HELP.get(k))
        submit = st.form_submit_button("권한 변경 검토", type="primary", use_container_width=True)
    pending_key = "hw_admin_access_pending"
    if submit:
        patch = changed(values, edited)
        st.session_state.pop(pending_key, None)
        if not patch:
            st.info("변경한 권한이 없습니다.")
            return
        st.session_state[pending_key] = (key, rev, patch)
    pending = st.session_state.get(pending_key)
    if not pending:
        return
    owner, revision, patch = pending
    if owner!=key or revision!=rev:
        st.session_state.pop(pending_key, None)
        return
    st.markdown("#### 저장할 변경 사항")
    st.caption("검토 후 항목을 더 바꿨다면 ‘권한 변경 검토’를 다시 눌러 주세요.")
    st.table([{"항목":names[k], "현재":"허용" if values[k] else "제한",
               "변경":"허용" if v else "제한"} for k,v in patch.items()])
    if "app.workspace" in patch or PUBLISH in patch:
        st.warning("WORKSPACE 접근 또는 브리핑 게시 권한이 변경됩니다.")
    cancel, save = st.columns(2)
    if cancel.button("취소", key=key+"_cancel", use_container_width=True):
        st.session_state.pop(pending_key, None)
        st.rerun()
    tag = hashlib.sha256(json.dumps(patch, sort_keys=True).encode()).hexdigest()[:16]
    if save.button("검토한 권한 저장", type="primary", key=f"{key}_{rev}_{tag}", use_container_width=True):
        result = auth._request("POST", "/rest/v1/rpc/admin_save_workspace_access", admin=True, json={
            "p_actor": actor, "p_target": uid, "p_before": {k:values[k] for k in patch}, "p_after": patch})
        if result is not True:
            raise HwarangAuthError("권한 저장 결과를 확인할 수 없습니다. 최신 상태를 다시 확인해 주세요.")
        st.session_state.pop(pending_key, None)
        st.session_state.pop("hw_admin_read_cache_v1", None)
        st.session_state[key+"_saved"] = True
        if actor == uid:
            state = dict(st.session_state.get("hwarang_auth") or {})
            state["profile_checked_at"] = 0
            st.session_state["hwarang_auth"] = state
        st.rerun()

BULK = "hw_admin_access_batch"


def _bulk_rpc(auth, actor, targets, patch, expected=None):
    result = auth._request("POST", "/rest/v1/rpc/admin_workspace_bulk_access", admin=True,
                           json={"p_actor": actor, "p_targets": targets, "p_patch": patch,
                                 "p_expected": expected})
    if not (isinstance(result, dict) and result.get("applied") is (expected is not None)
            and set(result.get("before", {})) == set(targets) and result.get("patch") == patch):
        raise HwarangAuthError("권한 처리 결과를 확인하지 못했습니다. 최신 상태를 다시 조회해 주세요.")
    return result


def render_bulk(auth, actor, users, refs, label):
    """Freeze the reviewed selection and values until cancel or explicit save."""
    choices = [uid for uid,u in users.items() if uid!=actor and u.get("is_active")
               and u.get("system_role_code") in ("user","admin")]
    names = {"app."+k: name + " 접근" for k,name in APPS.items()}
    groups = defaultdict(list)
    groups["apps"] = list(names)
    for item in visible_permissions(refs):
        k = item["permission_code"]
        if k == REVIEW_PERMISSION:
            continue
        names[k] = DISPLAY.get(k,item.get("display_name") or k)
        groups["editor" if k==PUBLISH else item["app_code"]].append(k)
    if not choices:
        st.info("일괄 변경 가능한 계정이 없습니다.")
        return
    message = st.session_state.pop(BULK+"_done", None)
    if message:
        st.success(message)
    st.caption("활성 계정을 선택하세요. 조직별 선택과 권한 복사·프리셋은 전체 권한표에서 이용하세요. 최고관리자는 개인별로 설정합니다.")
    targets = st.multiselect("대상 계정", choices, format_func=label, placeholder="이름, 로그인 ID 또는 소속으로 찾기",
                             key="hw_admin_multi_targets")
    if not targets:
        st.session_state.pop(BULK, None)
        return
    targets = sorted(targets)
    st.write(f"선택한 계정 {len(targets)}명")
    rev = hashlib.sha256(json.dumps([actor,targets],sort_keys=True).encode()).hexdigest()[:16]
    preview = st.session_state.get(BULK)
    if preview and preview[0]!=rev:
        st.session_state.pop(BULK, None)
        preview = None
    if not preview:
        st.caption("앱 접근을 끄면 해당 앱의 기능도 사용할 수 없습니다. ‘변경 안 함’으로 둔 항목은 각자 현재 설정을 유지합니다.")
        with st.form("hw_bulk_form_"+rev):
            patch = {}
            for section, title in [("apps","앱 접근"),*APPS.items(),("editor","브리핑 게시 관리")]:
                if not groups[section]:
                    continue
                with st.expander(title, expanded=section=="workspace"):
                    cols=st.columns(2 if len(groups[section])>1 else 1)
                    for i,k in enumerate(groups[section]):
                        choice = cols[i%len(cols)].selectbox(
                            names[k], ["변경 안 함","허용","제한"], key=f"hw_multi_{rev}_{k}", help=HELP.get(k))
                        if choice!="변경 안 함":
                            patch[k] = choice=="허용"
            submitted=st.form_submit_button("일괄 변경 미리보기", type="primary", use_container_width=True)
        if not submitted:
            return
        if not patch:
            st.info("허용 또는 제한할 항목을 선택해 주세요.")
            return
        result = _bulk_rpc(auth, actor, targets, patch)
        if not result["changes"]:
            st.info("선택한 계정이 이미 같은 설정을 사용합니다. 변경할 항목이 없습니다.")
            return
        st.session_state[BULK]=(rev,result)
        st.rerun()
    _,result = preview
    expected = {k:result[k] for k in ("before","patch")}
    patch = result["patch"]
    count,changes = result["changed_users"],result["changes"]
    st.subheader(f"변경 대상 {count}명 · 권한 {changes}건")
    st.caption(f"선택한 계정 중 {len(targets)-count}명은 이미 같은 설정입니다. 변경되는 항목만 저장하고 계정별로 기록합니다.")
    rows=[]
    for uid in targets:
        previous=result["before"][uid]
        edits=[{"대상":label(uid),"항목":names[k],"현재":"허용" if previous[k] else "제한",
                "변경":"허용" if value else "제한"} for k,value in patch.items() if previous[k]!=value]
        rows.extend(edits or [{"대상":label(uid),"항목":"변경 없음","현재":"—","변경":"—"}])
    st.dataframe(rows, hide_index=True, use_container_width=True)
    if "app.workspace" in patch or PUBLISH in patch:
        st.warning("WORKSPACE 접근 또는 브리핑 게시 권한이 포함되어 있습니다.")
    tag = hashlib.sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest()[:16]
    cancel,confirm=st.columns(2)
    if cancel.button("선택 다시 하기", key="hw_bulk_cancel", use_container_width=True):
        st.session_state.pop(BULK,None)
        st.rerun()
    if confirm.button(f"{count}명에게 {changes}건 적용", key="hw_bulk_save_"+tag, type="primary", use_container_width=True):
        st.session_state.pop(BULK,None)
        saved=_bulk_rpc(auth,actor,targets,patch,expected)
        st.session_state.pop("hw_admin_read_cache_v1", None)
        st.session_state[BULK+"_done"] = f"{saved['changed_users']}명의 권한 {saved['changes']}건을 변경했습니다."
        st.rerun()

