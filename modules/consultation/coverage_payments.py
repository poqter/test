"""One current-month premium rule for the analysis workbook and both PDFs."""
from collections import Counter
import re

from modules.consultation.analyzer_model import _format_won_text, _is_fully_paid

ACTIVE = "납입 중"
PAID = "완납"
ESTIMATED = "완납 추정"
UNKNOWN = "확인 필요"
WAIVED = "납입면제"
SINGLE = "일시납"
OTHER = "월납 외"
FUTURE = "납입 전"


def payment_status(row):
    """Never interpret zero remaining on an uncalculable contract as completion."""
    cycle = re.sub(r"\s+", "", str(row.get("payment_cycle") or "")).split("/")[0]
    count = re.sub(r"\s+", "", str(row.get("payment_count") or ""))
    if row.get("payment_waived") or WAIVED in (cycle, count):
        return WAIVED
    if cycle == SINGLE or count == SINGLE:
        return SINGLE
    if row.get("fully_paid") or cycle in ("납입완료", PAID) or count in ("납입완료", PAID):
        return PAID
    if _is_fully_paid(count):
        return ESTIMATED if "paid_count" in row else PAID
    if cycle and cycle != "월납":
        return OTHER if re.fullmatch(r"(?:연|년|반기|분기|반년|[0-9]+개월)납", cycle) else UNKNOWN
    if row.get("premium_missing") or row.get("payment_unknown") or not row.get("monthly") or row["monthly"] < 0:
        return UNKNOWN
    if row.get("paid_count") == 0:
        return FUTURE
    if cycle != "월납" and not re.fullmatch(r"[\d,]+/[\d,]+회?", count):
        return UNKNOWN
    return ACTIVE


def monthly_summary(rows):
    statuses = [payment_status(row) for row in rows]
    counts = Counter(statuses)
    total = sum(row["monthly"] for row, status in zip(rows, statuses) if status == ACTIVE)
    # A partial sum is useful, but a wholly unknown bill is not a confirmed zero.
    amount = UNKNOWN if not counts[ACTIVE] and counts[UNKNOWN] else _format_won_text(total)
    return amount, counts
