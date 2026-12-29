import streamlit as st

from modules.shared.ui_components import page_footer, page_header

APP_VERSION = "2.1.0"


TAX_RATE = 0.154
DEPOSIT_REPEAT_YEARS = 10


def format_currency(value_manwon: float) -> str:
    """만원 단위 값을 자연스러운 원화 문자열로 변환합니다."""
    won = int(round(value_manwon * 10_000))
    sign = "-" if won < 0 else ""
    won = abs(won)

    if won >= 100_000_000 and won % 1_000_000 == 0:
        eok = won / 100_000_000
        text = f"{eok:,.2f}".rstrip("0").rstrip(".")
        return f"{sign}{text}억원"
    if won % 10_000 == 0:
        return f"{sign}{won // 10_000:,}만원"
    return f"{sign}{won:,}원"


def calculate_deposit(monthly_manwon: float, annual_rate: float) -> dict:
    """기존 방식대로 1년 적금의 단리 세후이자를 10회 합산합니다."""
    monthly_rate = annual_rate / 100 / 12
    interest_weight = sum(12 - month for month in range(12))  # 12+...+1 = 78
    one_year_principal = monthly_manwon * 12
    pretax_interest = monthly_manwon * monthly_rate * interest_weight
    tax = pretax_interest * TAX_RATE
    aftertax_interest = pretax_interest - tax
    ten_year_interest = aftertax_interest * DEPOSIT_REPEAT_YEARS

    return {
        "one_year_principal": one_year_principal,
        "pretax_interest": pretax_interest,
        "tax": tax,
        "aftertax_interest": aftertax_interest,
        "ten_year_interest": ten_year_interest,
        "ten_year_total_paid": monthly_manwon * 12 * DEPOSIT_REPEAT_YEARS,
        "interest_weight": interest_weight,
    }


def calculate_shortpay(
    monthly_manwon: float,
    pay_years: int,
    refund_rate: float,
) -> dict:
    total_premium = monthly_manwon * 12 * pay_years
    refund_amount = total_premium * refund_rate / 100
    refund_gain = refund_amount - total_premium

    return {
        "total_premium": total_premium,
        "refund_amount": refund_amount,
        "refund_gain": refund_gain,
    }


def calculate_required_deposit_rate(
    monthly_manwon: float,
    target_gain_manwon: float,
    interest_weight: int = 78,
) -> float:
    """기존 단리 방식에서 목표 이익에 도달하기 위한 적금 연이율입니다."""
    if monthly_manwon <= 0 or target_gain_manwon <= 0:
        return 0.0
    monthly_rate = (
        (target_gain_manwon / DEPOSIT_REPEAT_YEARS)
        / (monthly_manwon * interest_weight * (1 - TAX_RATE))
    )
    return monthly_rate * 12 * 100


def calculate_required_monthly_payment(
    annual_rate: float,
    target_gain_manwon: float,
    interest_weight: int = 78,
) -> float:
    """현재 금리에서 목표 이익에 도달하기 위한 적금 월납입액입니다."""
    monthly_rate = annual_rate / 100 / 12
    denominator = monthly_rate * interest_weight * (1 - TAX_RATE) * DEPOSIT_REPEAT_YEARS
    if denominator <= 0:
        return 0.0
    return target_gain_manwon / denominator


def compare_equal_cashflows(monthly, annual_rate, pay_years, refund_rate, reinvest=True, deposit_tax=15.4, refund_tax=15.4):
    """Ten-year illustrative cash flows; annual settlement, beginning-month payments.

    Each year's 12 monthly deposits earn weights 12..1. Previous maturity funds
    earn a full year only when reinvest is selected. Tax is applied to positive
    annual deposit interest and to positive insurance gain, as user assumptions.
    Units are unchanged (UI: ten-thousand KRW). No implied tax qualification.
    """
    if monthly < 0 or not 0 <= annual_rate <= 100 or pay_years not in range(1,11):
        raise ValueError('납입금액·금리·납입기간을 확인해 주세요.')
    if not 0 <= deposit_tax <= 100 or not 0 <= refund_tax <= 100 or refund_rate < 0:
        raise ValueError('세율과 환급률을 확인해 주세요.')
    balance=0.0; cash=0.0; total_tax=0.0; rows=[]
    rate=annual_rate/100
    for year in range(1,11):
        contribution=monthly*12 if year<=pay_years else 0
        interest=(balance*rate if reinvest else 0)+(monthly*rate*78/12 if year<=pay_years else 0)
        tax=max(0,interest)*deposit_tax/100; total_tax+=tax
        if reinvest: balance+=contribution+interest-tax
        else: cash+=contribution+interest-tax
        rows.append({'연도':year,'연간 납입':contribution,'세전 이자':interest,'가정 세금':tax,'보유자산':balance+cash})
    principal=monthly*12*pay_years
    refund=principal*refund_rate/100
    insurance_tax=max(0,refund-principal)*refund_tax/100
    return {'principal':principal,'deposit_assets':balance+cash,'deposit_tax':total_tax,
            'insurance_assets':refund-insurance_tax,'insurance_tax':insurance_tax,'rows':rows}

def render_styles() -> None:
    st.markdown(
        """
        <style>
        .st-key-ds_report, .st-key-ds_inputs {
            --hw-navy: #16324f;
            --hw-blue: #2f6fa3;
            --hw-blue-soft: #eaf2f8;
            --hw-gold: #c9963d;
            --hw-gold-deep: #a87422;
            --hw-gold-soft: #fbf5e9;
            --hw-text: #203247;
            --hw-muted: #6e7e90;
            --hw-line: #dce4ec;
            --hw-surface: #ffffff;
        }

        h1 a, h2 a, h3 a { display: none !important; }

        div[data-testid="stForm"] {
            padding: 24px 24px 20px;
            border: 1px solid rgba(47, 111, 163, 0.18);
            border-radius: 18px;
            background:
                radial-gradient(circle at 100% 0%, rgba(201,150,61,.10), transparent 32%),
                linear-gradient(145deg, rgba(255,255,255,.98), rgba(244,248,252,.98));
            box-shadow: 0 12px 30px rgba(22, 50, 79, 0.07);
        }

        div[data-testid="stForm"] label p {
            color: var(--hw-text);
            font-weight: 650;
        }

        div[data-testid="stForm"] div[data-baseweb="input"] > div,
        div[data-testid="stForm"] div[data-baseweb="select"] > div {
            border-color: rgba(47, 111, 163, 0.20);
            background: rgba(255,255,255,.94);
        }

        div[data-testid="stFormSubmitButton"] button {
            min-height: 48px;
            border: 0;
            border-radius: 12px;
            color: white;
            font-weight: 750;
            background: linear-gradient(135deg, var(--hw-navy), var(--hw-blue));
            box-shadow: 0 8px 18px rgba(22, 50, 79, 0.18);
            transition: transform .16s ease, box-shadow .16s ease;
        }

        div[data-testid="stFormSubmitButton"] button:hover {
            transform: translateY(-1px);
            box-shadow: 0 11px 24px rgba(22, 50, 79, 0.24);
        }

        .hw-input-heading {
            display: flex;
            align-items: center;
            gap: 10px;
            margin: 0 0 14px;
            color: var(--hw-navy);
            font-size: 17px;
            font-weight: 750;
        }

        .hw-input-heading::before {
            content: "";
            width: 5px;
            height: 19px;
            border-radius: 999px;
            background: linear-gradient(var(--hw-gold), var(--hw-gold-deep));
        }

        .hw-result-hero {
            margin: 22px 0 4px;
            padding: 25px 18px 22px;
            text-align: center;
            border: 1px solid rgba(201,150,61,.26);
            border-radius: 18px;
            background: linear-gradient(135deg, var(--hw-gold-soft), #ffffff 68%);
        }

        .hw-result-context { color: var(--hw-muted); font-size: 14px; }
        .hw-result-title { margin-top: 6px; color: var(--hw-navy); font-size: 28px; font-weight: 800; }
        .hw-result-title strong { color: var(--hw-gold-deep); }
        .hw-result-basis { margin-top: 7px; color: var(--hw-muted); font-size: 13px; }

        .hw-chart {
            position: relative;
            min-height: 430px;
            display: flex;
            justify-content: center;
            align-items: flex-end;
            gap: clamp(64px, 13vw, 145px);
            padding: 38px 28px 18px;
            margin: 0 0 12px;
            border-bottom: 1px solid var(--hw-line);
        }

        .hw-chart-grid {
            position: absolute;
            inset: 38px 0 64px;
            z-index: 0;
            background: repeating-linear-gradient(
                to bottom,
                rgba(110,126,144,.12) 0,
                rgba(110,126,144,.12) 1px,
                transparent 1px,
                transparent 74px
            );
        }

        .hw-bar-group { position: relative; z-index: 1; width: min(176px, 31vw); text-align: center; }
        .hw-bar-value { margin-bottom: 8px; color: var(--hw-navy); font-size: 19px; font-weight: 800; }
        .hw-bar-value-deposit { color: #58718a; }
        .hw-bar-value-shortpay {
            color: var(--hw-gold-deep);
            font-size: 23px;
            text-shadow: 0 2px 10px rgba(168,116,34,.16);
        }
        .hw-bar {
            display: flex;
            align-items: center;
            justify-content: center;
            min-height: 56px;
            border-radius: 9px 9px 2px 2px;
            box-shadow: 0 8px 18px rgba(22,50,79,.10);
        }
        .hw-bar span { font-size: 13px; line-height: 1.38; font-weight: 750; }
        .hw-deposit-bar {
            color: white;
            background: linear-gradient(180deg, #8eacc5, #5f83a2);
            opacity: .84;
        }
        .hw-shortpay-bar {
            color: white;
            background: linear-gradient(180deg, #e3bc69, var(--hw-gold-deep));
            box-shadow: 0 13px 28px rgba(168,116,34,.25), 0 0 0 3px rgba(201,150,61,.09);
        }
        .hw-bar-name { margin-top: 11px; color: var(--hw-navy); font-size: 17px; font-weight: 800; }
        .hw-bar-detail { margin-top: 3px; color: var(--hw-muted); font-size: 12px; }

        .hw-profit-badge {
            position: absolute;
            left: 38%;
            z-index: 4;
            width: max-content;
            max-width: 230px;
            padding: 12px 18px 11px;
            transform: translateX(-50%);
            overflow: hidden;
            white-space: nowrap;
            border: 1px solid rgba(47,111,163,.30);
            border-radius: 15px;
            color: var(--hw-navy);
            background: linear-gradient(145deg, rgba(255,253,248,.98), rgba(244,248,252,.98));
            box-shadow:
                0 12px 28px rgba(22,50,79,.12),
                inset 0 1px 0 rgba(255,255,255,.96);
            text-align: center;
        }

        .hw-profit-badge::before {
            content: "";
            position: absolute;
            inset: 0 0 auto;
            height: 3px;
            background: linear-gradient(90deg, var(--hw-blue), var(--hw-gold), var(--hw-gold-deep));
        }

        .hw-profit-badge span {
            display: block;
            color: #61758a;
            font-size: 12px;
            font-weight: 750;
            letter-spacing: -.15px;
        }

        .hw-profit-badge strong {
            display: block;
            margin-top: 2px;
            color: #c43f3f;
            font-size: 23px;
            font-weight: 900;
            letter-spacing: -.6px;
            text-shadow: 0 3px 12px rgba(196,63,63,.12);
        }

        .hw-timeline {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            margin: 24px 0 26px;
        }

        .hw-phase {
            position: relative;
            padding: 15px 7px 0;
            text-align: center;
            border-top: 2px solid var(--hw-line);
        }

        .hw-phase::before {
            content: "";
            position: absolute;
            top: -6px;
            left: calc(50% - 5px);
            width: 10px;
            height: 10px;
            border-radius: 50%;
            background: var(--hw-line);
        }

        .hw-phase-main { color: var(--hw-navy); font-size: 13px; font-weight: 750; }
        .hw-phase-sub { margin-top: 3px; color: var(--hw-muted); font-size: 11px; line-height: 1.35; }
        .hw-phase-point { border-top-color: var(--hw-gold); }
        .hw-phase-point::before { background: var(--hw-gold); box-shadow: 0 0 0 4px rgba(201,150,61,.14); }

        .hw-calc-grid {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 18px;
            margin-top: 8px;
        }

        .hw-calc-card {
            padding: 18px 19px 15px;
            border: 1px solid var(--hw-line);
            border-radius: 14px;
            background: var(--hw-surface);
            box-shadow: 0 7px 19px rgba(22,50,79,.05);
        }

        .hw-calc-title { margin-bottom: 9px; color: var(--hw-navy); font-size: 15px; font-weight: 800; }
        .hw-calc-row { display: flex; justify-content: space-between; gap: 16px; padding: 7px 0; border-bottom: 1px solid rgba(220,228,236,.72); color: var(--hw-muted); font-size: 13px; }
        .hw-calc-row:last-child { border-bottom: 0; }
        .hw-calc-row span:last-child { color: var(--hw-text); font-weight: 700; text-align: right; }
        .hw-calc-result span { color: var(--hw-navy) !important; font-weight: 800 !important; }
        .hw-calc-card-deposit { border-top: 3px solid rgba(47,111,163,.58); }
        .hw-calc-card-shortpay { border-top: 3px solid rgba(201,150,61,.72); }
        .hw-calc-card-deposit .hw-calc-result span:last-child { color: var(--hw-blue) !important; }
        .hw-calc-card-shortpay .hw-calc-result span:last-child {
            color: var(--hw-gold-deep) !important;
            font-size: 16px;
        }

        .hw-rate-box {
            margin-top: 18px;
            display: grid;
            grid-template-columns: 1fr 1fr;
            padding: 0;
            border: 1px solid rgba(47,111,163,.22);
            border-radius: 16px;
            color: var(--hw-text);
            background: linear-gradient(135deg, #f4f9fd, var(--hw-blue-soft));
            box-shadow: 0 9px 22px rgba(22,50,79,.07);
            overflow: hidden;
        }
        .hw-rate-panel {
            min-width: 0;
            padding: 21px 24px 19px;
            text-align: center;
        }
        .hw-rate-panel + .hw-rate-panel {
            border-left: 1px solid rgba(47,111,163,.18);
            background: rgba(255,255,255,.34);
        }
        .hw-rate-label { color: var(--hw-muted); font-size: 14px; font-weight: 650; }
        .hw-rate-main {
            display: flex;
            align-items: center;
            justify-content: center;
            flex-wrap: wrap;
            gap: 2px 4px;
            min-height: 44px;
            margin-top: 5px;
            color: var(--hw-navy);
            font-size: 18px;
            font-weight: 750;
        }
        .hw-rate-percent,
        .hw-required-amount {
            display: inline-block;
            margin: 0 4px;
            font-size: 34px;
            line-height: 1.1;
            font-weight: 900;
            letter-spacing: -.5px;
        }
        .hw-rate-percent {
            color: #d83b3b;
            text-shadow: 0 3px 13px rgba(216,59,59,.13);
        }
        .hw-required-amount {
            color: #176fa7;
            text-shadow: 0 3px 13px rgba(23,111,167,.12);
        }
        .hw-current-rate { color: var(--hw-navy); font-weight: 850; }

        .hw-note { margin-top: 14px; color: var(--hw-muted); font-size: 11px; line-height: 1.55; }
        .hw-print-head { display:none; }

        @media (max-width: 680px) {
            .hw-result-title { font-size: 23px; }
            .hw-chart { gap: 36px; padding-left: 8px; padding-right: 8px; }
            .hw-bar-group { width: 132px; }
            .hw-profit-badge {
                left: 34%;
                max-width: 174px;
                padding: 9px 11px 8px;
            }
            .hw-profit-badge span { font-size: 10px; }
            .hw-profit-badge strong { font-size: 18px; }
            .hw-timeline { grid-template-columns: 1fr 1fr; gap: 22px 0; }
            .hw-calc-grid { grid-template-columns: 1fr; }
            .hw-rate-box { grid-template-columns: 1fr; }
            .hw-rate-panel + .hw-rate-panel {
                border-top: 1px solid rgba(47,111,163,.18);
                border-left: 0;
            }
            .hw-rate-percent,
            .hw-required-amount { font-size: 29px; }
        }

        @page { size: A4 portrait; margin: 9mm; }

        @media print {
            header, footer, [data-testid="stSidebar"], [data-testid="stHeader"], [data-testid="stToolbar"],
            [data-testid="stStatusWidget"], [data-testid="stForm"], [data-testid="stExpander"],
            [data-testid="stAlert"], .stButton, .stDownloadButton, .hw-page-head, .hw-page-footer,
            .hw-section-head {
                display: none !important;
            }

            /* 숨긴 화면 요소의 Streamlit 바깥 래퍼와 그 사이 간격까지 제거합니다. */
            [data-testid="stElementContainer"]:has(.hw-page-head),
            [data-testid="stElementContainer"]:has(.hw-page-footer),
            [data-testid="stElementContainer"]:has(.hw-section-head),
            [data-testid="stElementContainer"]:has([data-testid="stExpander"]),
            [data-testid="stElementContainer"]:has([data-testid="stForm"]),
            [data-testid="stElementContainer"]:has([data-testid="stAlert"]) {
                display: none !important;
                margin: 0 !important;
                padding: 0 !important;
            }

            html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], main {
                -webkit-print-color-adjust: exact !important;
                print-color-adjust: exact !important;
                height: auto !important;
                max-height: none !important;
                overflow: visible !important;
            }

            * { scrollbar-width: none !important; }
            *::-webkit-scrollbar { display: none !important; width: 0 !important; height: 0 !important; }

            .hw-print-head {
                display:flex !important; align-items:center; justify-content:space-between; gap:1rem;
                margin:0 0 6mm; padding:0 0 3mm; border-bottom:1px solid #D7E2EB;
            }
            .hw-print-title { color:#16324F; font-size:18pt; font-weight:800; letter-spacing:-.04em; }
            .hw-print-brand { display:flex; align-items:center; gap:3mm; color:#16324F; font-size:9pt; font-weight:750; }
            .hw-print-mark { width:8mm; height:8mm; display:grid; place-items:center; border-radius:2mm;
                background:#1769DC; color:#FFF; font-weight:850; }
            .hw-print-divider { width:1px; height:8mm; background:#C7D7E5; }

            [data-testid="stAppViewBlockContainer"], [data-testid="stMainBlockContainer"],
            .stMainBlockContainer, main .block-container {
                max-width:none !important; padding:0 !important; margin:0 !important;
            }

            .block-container {
                max-width: none !important;
                padding: 0 !important;
            }

            .hw-result-hero {
                margin-top: 0;
                padding: 18px 16px 16px;
                break-inside: avoid;
            }
            .hw-result-context { font-size: 11pt; }
            .hw-result-title { font-size: 23pt; }
            .hw-result-basis { font-size: 10.5pt; }

            .hw-chart {
                min-height: 365px;
                padding-top: 28px;
                break-inside: avoid;
            }
            .hw-bar-value { font-size: 15pt; }
            .hw-bar-value-shortpay { font-size: 18pt; }
            .hw-bar span { font-size: 10.5pt; }
            .hw-bar-name { font-size: 14pt; }
            .hw-bar-detail { font-size: 10pt; }
            .hw-profit-badge span { font-size: 10pt; }
            .hw-profit-badge strong { font-size: 18pt; }

            .hw-timeline {
                margin: 18px 0 20px;
                break-inside: avoid;
            }
            .hw-phase-main { font-size: 10.5pt; }
            .hw-phase-sub { font-size: 9.5pt; }

            .hw-calc-grid,
            .hw-rate-box { break-inside: avoid; }
            .hw-calc-card {
                padding: 14px 16px 12px;
                box-shadow: none;
            }
            .hw-calc-title { font-size: 12pt; }
            .hw-calc-row {
                padding: 5px 0;
                font-size: 10.5pt;
            }
            .hw-calc-card-shortpay .hw-calc-result span:last-child { font-size: 12.5pt; }

            .hw-rate-panel { padding: 16px 18px 14px; }
            .hw-rate-label { font-size: 11pt; }
            .hw-rate-main { font-size: 14pt; }
            .hw-rate-percent,
            .hw-required-amount { font-size: 25pt; }
            .hw-note { font-size: 9.5pt; line-height: 1.5; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_bar_chart(
    monthly: float,
    pay_years: int,
    deposit_interest: float,
    refund_gain: float,
    advantage: float,
) -> None:
    chart_max = max(deposit_interest, refund_gain) or 1
    deposit_height = deposit_interest / chart_max * 300
    shortpay_height = refund_gain / chart_max * 300
    gain_multiple = refund_gain / deposit_interest if deposit_interest > 0 else 0

    # 기존 프리미엄 배지 위치를 막대 높이에 맞춰 유지합니다.
    bar_baseline_y = 358
    deposit_top_y = bar_baseline_y - deposit_height
    shortpay_top_y = bar_baseline_y - shortpay_height
    badge_top = max(64, min(184, (deposit_top_y + shortpay_top_y) / 2 - 62))

    if gain_multiple >= 1:
        badge_eyebrow = "단기납 예상 이익"
        badge_value = f"적금의 약 {gain_multiple:,.1f}배"
    else:
        badge_eyebrow = "현재 조건의 예상 이익"
        badge_value = "적금이 더 큽니다"

    st.markdown(
        f"""
        <div class="hw-chart" role="img" aria-label="적금 10년 누적 세후이자와 단기납 10년 예상 환급차익 비교">
            <div class="hw-chart-grid"></div>
            <div class="hw-profit-badge" style="top:{badge_top:.1f}px">
                <span>{badge_eyebrow}</span>
                <strong>{badge_value}</strong>
            </div>
            <div class="hw-bar-group">
                <div class="hw-bar-value hw-bar-value-deposit">{format_currency(deposit_interest)}</div>
                <div class="hw-bar hw-deposit-bar" style="height:{deposit_height:.1f}px"></div>
                <div class="hw-bar-name">적금 세후이자</div>
                <div class="hw-bar-detail">월 {format_currency(monthly)} · 1년 적금 10회<br>총 {format_currency(monthly * 120)} 납입</div>
            </div>
            <div class="hw-bar-group">
                <div class="hw-bar-value hw-bar-value-shortpay">{format_currency(refund_gain)}</div>
                <div class="hw-bar hw-shortpay-bar" style="height:{shortpay_height:.1f}px"></div>
                <div class="hw-bar-name">단기납 환급차익</div>
                <div class="hw-bar-detail">월 {format_currency(monthly)} · {pay_years}년납<br>총 {format_currency(monthly * 12 * pay_years)} 납입</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_timeline(pay_years: int) -> None:
    holding_years = 10 - pay_years
    if pay_years >= 10:
        holding_title = "별도 거치 없음"
        holding_subtitle = "10년까지 보험료 납입"
    else:
        holding_title = f"{pay_years + 1}~9년 유지"
        holding_subtitle = f"추가납입 없이 약 {holding_years}년 유지"
    st.markdown(
        f"""
        <div class="hw-timeline">
            <div class="hw-phase">
                <div class="hw-phase-main">1~{pay_years}년 납입</div>
                <div class="hw-phase-sub">보험료 납입</div>
            </div>
            <div class="hw-phase">
                <div class="hw-phase-main">{holding_title}</div>
                <div class="hw-phase-sub">{holding_subtitle}</div>
            </div>
            <div class="hw-phase hw-phase-point">
                <div class="hw-phase-main">10년 주요 시점</div>
                <div class="hw-phase-sub">환급률·비과세 요건 확인</div>
            </div>
            <div class="hw-phase">
                <div class="hw-phase-main">해지 또는 계속 유지</div>
                <div class="hw-phase-sub">설계서에 따라 환급금 추가 증가 가능</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_calculation_details(deposit: dict, shortpay: dict, pay_years: int, refund_rate: float) -> None:
    st.markdown(
        f"""
        <div class="hw-calc-grid">
            <div class="hw-calc-card hw-calc-card-deposit">
                <div class="hw-calc-title">적금 계산 내역</div>
                <div class="hw-calc-row"><span>1년 납입원금</span><span>{format_currency(deposit['one_year_principal'])}</span></div>
                <div class="hw-calc-row"><span>1년 세전이자</span><span>{format_currency(deposit['pretax_interest'])}</span></div>
                <div class="hw-calc-row"><span>이자소득세 15.4%</span><span>{format_currency(deposit['tax'])}</span></div>
                <div class="hw-calc-row"><span>1년 세후이자</span><span>{format_currency(deposit['aftertax_interest'])}</span></div>
                <div class="hw-calc-row hw-calc-result"><span>10년 누적 세후이자</span><span>{format_currency(deposit['ten_year_interest'])}</span></div>
            </div>
            <div class="hw-calc-card hw-calc-card-shortpay">
                <div class="hw-calc-title">단기납 계산 내역</div>
                <div class="hw-calc-row"><span>납입기간</span><span>{pay_years}년</span></div>
                <div class="hw-calc-row"><span>총납입보험료</span><span>{format_currency(shortpay['total_premium'])}</span></div>
                <div class="hw-calc-row"><span>10년 예상 환급률</span><span>{refund_rate:,.1f}%</span></div>
                <div class="hw-calc-row"><span>10년 예상 해지환급금</span><span>{format_currency(shortpay['refund_amount'])}</span></div>
                <div class="hw-calc-row hw-calc-result"><span>예상 환급차익</span><span>{format_currency(shortpay['refund_gain'])}</span></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def run():
    render_styles()
    page_header("고객 상담", "적금 vs 단기납", "상담 조건을 입력한 뒤 10년 예상 이익을 비교하세요.", "DS")
    if "ds_monthly" not in st.session_state:
        st.session_state.pop("ds_compared", None)
    with st.container(key="ds_inputs"):
        with st.expander("조건 변경", expanded=True):
            with st.form("ds_compare_conditions"):
                left, right = st.columns(2)
                monthly = left.number_input("월납입액 (만원)", min_value=1, value=100, step=1, key="ds_monthly")
                annual_rate = left.number_input("적금 연이율 (%)", 0.1, 100.0, 3.0, 0.1)
                pay_years = right.selectbox("단기납 납입기간", [5, 7, 10], format_func=lambda y: f"{y}년납")
                refund_rate = right.number_input("10년 예상 해지환급률 (%)", 100.0, 300.0, 120.0, 0.1)
                submitted = st.form_submit_button("10년 예상 이익 비교", use_container_width=True)
    if submitted:
        st.session_state["ds_compared"] = (monthly, annual_rate, pay_years, refund_rate)
    if "ds_compared" not in st.session_state:
        return
    monthly, annual_rate, pay_years, refund_rate = st.session_state["ds_compared"]
    st.markdown("""<style>
    @media print {
      .st-key-ds_inputs {display:none!important}
      [data-testid="stMain"] :is(div,section):has(.st-key-ds_report) > :not(:has(.st-key-ds_report)):not(.st-key-ds_report) {display:none!important}
      .st-key-ds_report {break-inside:avoid;zoom:.82!important}
      .st-key-ds_report .hw-chart {min-height:325px;background-image:none!important}
    }
    </style>""", unsafe_allow_html=True)
    with st.container(key="ds_report"):
        render_result(monthly, annual_rate, pay_years, refund_rate)
    from modules.shared.ui_components import print_result_button
    print_result_button()
    page_footer("적금 vs 단기납", APP_VERSION)


def render_result(monthly, annual_rate, pay_years, refund_rate):
    deposit = calculate_deposit(monthly, annual_rate)
    shortpay = calculate_shortpay(monthly, pay_years, refund_rate)
    advantage = shortpay["refund_gain"] - deposit["ten_year_interest"]

    if round(advantage * 10000) == 0:
        headline = "두 예상 이익이 같습니다"
    elif advantage > 0:
        headline = f"단기납의 예상 환급차익이 <strong>{format_currency(advantage)} 더 큽니다</strong>"
    else:
        headline = f"현재 조건에서는 적금 누적 세후이자가 <strong>{format_currency(abs(advantage))} 더 큽니다</strong>"

    st.markdown(
        '''<div class="hw-print-head">
          <div class="hw-print-title">적금 vs 단기납 10년 예상 이익 비교</div>
          <div class="hw-print-brand"><span class="hw-print-mark">H</span><span class="hw-print-divider"></span><span>화랑 WORKSPACE</span></div>
        </div>''',
        unsafe_allow_html=True,
    )

    st.markdown(
        f"""
        <div class="hw-result-hero">
            <div class="hw-result-context">월 {format_currency(monthly)} · 적금 연 {annual_rate:g}% · {pay_years}년납 · 10년 예상 환급률 {refund_rate:g}%</div>
            <div class="hw-result-title">{headline}</div>
            <div class="hw-result-basis">적금 1년 만기 10회 반복 · 단기납 {pay_years}년납 후 10년 시점</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    render_bar_chart(
        monthly,
        pay_years,
        deposit["ten_year_interest"],
        shortpay["refund_gain"],
        advantage,
    )
    render_timeline(pay_years)
    render_calculation_details(deposit, shortpay, pay_years, refund_rate)

    required_rate = calculate_required_deposit_rate(
        monthly,
        shortpay["refund_gain"],
        deposit["interest_weight"],
    )
    required_monthly = calculate_required_monthly_payment(
        annual_rate,
        shortpay["refund_gain"],
        deposit["interest_weight"],
    )

    st.markdown(
        f"""
        <div class="hw-rate-box">
            <div class="hw-rate-panel">
                <div class="hw-rate-label">단기납과 같은 예상 이익을 내려면</div>
                <div class="hw-rate-main">적금금리가 연 <span class="hw-rate-percent">{required_rate:,.2f}%</span> 필요합니다.</div>
            </div>
            <div class="hw-rate-panel">
                <div class="hw-rate-label">현재 금리 연 <span class="hw-current-rate">{annual_rate:,.1f}%</span>를 유지한다면</div>
                <div class="hw-rate-main">월납입액은 약 <span class="hw-required-amount">{required_monthly:,.0f}만원</span>이 필요합니다.</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div class="hw-note">
            적금은 1년 만기 10회 반복, 이자소득세 15.4% 적용, 만기금 재예치 제외 기준입니다. 단기납 환급차익은 세금 차감 전입니다.
            단기납은 10년에 반드시 해지해야 하는 상품이 아니며, 계속 유지하는 경우 상품의 해지환급금 예시표에 따라 환급금이 추가로 증가할 수 있습니다.
            실제 해지환급금과 비과세 적용 여부는 해당 상품의 설계서, 계약조건 및 관련 요건에 따라 달라질 수 있습니다.
        </div>
        """,
        unsafe_allow_html=True,
    )
