"""Source-declared scope and rule-pack metadata, not a legal verification claim."""
from functools import lru_cache
from html import escape
import json
from pathlib import Path

@lru_cache(maxsize=1)
def _pack():
    return json.loads((Path(__file__).resolve().parents[2] / 'data/calculator_rules.json').read_text(encoding='utf-8'))


def rule_for(name):
    return _pack()['calculators'].get(name, {})


def reference_label(name):
    year = rule_for(name).get("income_year")
    return f"{year}년 기준" if year else ""


def year_warning(name, today=None):
    from modules.shared.local_time import today_kst
    year = rule_for(name).get("income_year")
    current = (today or today_kst()).year
    if year and int(year) < current:
        return f"이 결과는 {year}년 기준입니다. {current}년 상담에는 해당 연도의 세율과 공제 조건을 별도로 확인하세요."
    return ""


def insurance_estimates(pension_base, health_base):
    """Combined monthly amounts before rounding, based on confirmed assessment bases."""
    from decimal import Decimal
    pension = Decimal(pension_base) * Decimal("0.10")
    health = Decimal(health_base) * Decimal("0.0719")
    care = health * Decimal("0.009994") / Decimal("0.0719")
    return pension, health, care


def _insurance_preview(st, name):
    with st.expander("2027년 직장가입자 보험료율과 월 보험료 미리보기"):
        st.caption("2027년 국민연금 10% · 건강보험 7.19% · 장기요양보험 0.9994%. 아래 두 금액은 상·하한 등을 반영한 공단 결정액을 입력하세요.")
        with st.form("rates_2027_" + name):
            pension = st.number_input("국민연금 기준소득월액(원)", min_value=0, value=0, step=1000)
            health = st.number_input("건강보험 보수월액(원)", min_value=0, value=0, step=1000)
            if st.form_submit_button("2027년 세 항목 미리보기"):
                if not pension or not health:
                    st.info("결정된 두 금액을 모두 입력하세요.")
                else:
                    st.write(f"기준소득월액 {pension:,}원 · 보수월액 {health:,}원")
                    for label, amount in zip(("국민연금", "건강보험", "장기요양보험"), insurance_estimates(pension, health)):
                        st.write(f"{label} 약 {amount:,.0f}원")
        st.caption("사업주와 근로자 부담을 합한 월 추정액입니다. 고용·산재보험, 감면, 고지액 절사 등은 제외합니다. 아래 기본 계산과 출력은 기존 기준을 사용합니다.")
        st.markdown("[국민연금공단](https://www.nps.or.kr/pnsinfo/ntpsklg/getOHAF0016M0.do?menuId=MN24001108) · [국민건강보험공단](https://edi.nhis.or.kr/portal/images/popup/20261208_pop01longdesc.html)")


def render_scope(name):
    import streamlit as st
    record = rule_for(name)
    if not record:
        return
    year = f"{record['income_year']}년 기준 · " if record.get('income_year') else ''
    st.markdown('<div class="hw-scope-label">' + escape(year + '입력한 조건 범위의 계산 · 규칙 ' + record['rule_version']) + '</div>', unsafe_allow_html=True)
    if warning := year_warning(name):
        st.warning(warning)
    if name in ('4대보험계산기', '법인 4대보험계산기'):
        _insurance_preview(st, name)
    with st.expander('적용 범위 · 계산 기준'):
        st.write(record['applies_to'])
        for note in record.get('limitations', []):
            st.caption(note)
        st.caption('법령 대조일은 원본 코드에 기재된 날짜입니다. 이 버전은 입력·표시·검증 구조 개선이며 새로운 법령 전수 검증 완료를 뜻하지 않습니다.')
        if record.get('source_declared_review_date'):
            st.caption('원본 기재 대조일: ' + record['source_declared_review_date'])
        for url in record.get('source_urls', []):
            st.markdown('[관련 공식 기준](' + url + ')')
