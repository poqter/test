"""Visit-level representative indemnity estimates, all amounts in KRW."""
from fractions import Fraction

PLANS = ("1세대 정액공제형", "2세대 정액공제형", "3세대 선택형Ⅱ", "4세대", "5세대 비중증")
INSTITUTIONS = ("의원", "병원", "종합병원", "상급종합병원")
FIELDS = ("급여 본인부담금", "공단부담금", "급여 전액본인부담금", "비급여")


def estimate(plan, inpatient, hospital, covered, fund, noncovered, cap, deductible=5000):
    """covered and noncovered are already reviewed eligible expenses."""
    if cap is None or min(covered, noncovered, cap, deductible) < 0:
        return None
    if inpatient:
        if plan in PLANS[:3]:
            return None  # contract-specific admission conditions
        payout = covered * Fraction(4, 5) + noncovered * (Fraction(7, 10) if plan == PLANS[3] else Fraction(1, 2))
    elif plan in PLANS[:3]:
        minimum = deductible if plan == PLANS[0] else (10000, 15000, 15000, 20000)[INSTITUTIONS.index(hospital)]
        if plan == PLANS[2]:
            minimum = max(minimum, Fraction(covered + 2 * noncovered, 10))
        payout = max(0, covered + noncovered - minimum)
    else:
        minimum = 20000 if hospital in INSTITUTIONS[2:] else 10000
        excess = max(minimum, Fraction(covered, 5))
        if covered and plan == PLANS[4]:
            if fund is None:
                return None
            excess = max(excess, Fraction(covered ** 2, covered + fund))
        share, floor = (Fraction(3, 10), 30000) if plan == PLANS[3] else (Fraction(1, 2), 50000)
        payout = min(cap, max(0, covered - excess)) + min(cap, max(0, noncovered - max(floor, noncovered * share)))
    return int(min(cap, payout)) if inpatient or plan in PLANS[:3] else int(payout)
