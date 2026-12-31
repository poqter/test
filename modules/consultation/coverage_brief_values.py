import re
import unicodedata
from modules.consultation.coverage_visual_brief import AXES, amount


def surgery_tier_breakdown(details, coverages):
    groups = {}
    ungraded = {}
    for row in details:
        category = row.get("standard", "")
        if category not in ("질병종수술", "상해종수술"):
            continue
        name = unicodedata.normalize("NFKC", row["raw"])
        # A plan range such as 1~5종 does not identify the tier of this amount.
        name = re.sub(r"[1-9]\d*\s*종?\s*(?:[~∼～–—-]|부터|내지)\s*(?:제\s*)?[1-9]\d*\s*종", "", name)
        tiers = set(re.findall(r"(?<!\d)([1-5])\s*종(?!류)", name))
        if not isinstance(row.get("value"), (float, int)):
            continue
        if len(tiers) != 1:
            amounts = ungraded.setdefault(category, {})
            contract = row["contract"]
            amounts[contract] = max(amounts.get(contract, 0), row["value"])
            continue
        tier = int(tiers.pop())
        contracts = groups.setdefault(category, {}).setdefault(tier, {})
        contract = row["contract"]
        contracts[contract] = max(contracts.get(contract, 0), row["value"])
    for category in ("질병종수술", "상해종수술"):
        identified = groups.get(category, {})
        for contract, value in enumerate(coverages.get(category, {}).get("values", [])):
            if not isinstance(value, (int, float)) or value <= 0:
                continue
            known_max = max((values.get(contract, 0) for values in identified.values()), default=0)
            if value > known_max:
                amounts = ungraded.setdefault(category, {})
                amounts[contract] = max(amounts.get(contract, 0), value)
    maximums = {category: sum(values.values()) for category, values in ungraded.items() if any(values.values())}
    return [(category[:2] + " · 종별 확인분", {tier: sum(values.values()) for tier, values in groups[category].items()})
            for category in ("질병종수술", "상해종수술") if category in groups], maximums


def cancer_treatment_rows(details):
    """Use individual contract riders. Fold alternative cancer sites only within a rider."""
    amounts = {}
    sites = {}
    seen = set()
    for index, row in enumerate(details):
        name = row["raw"].strip()
        compact = re.sub(r"\s+", "", name)
        value = None if row.get("brief_amount_missing") else row.get("value")
        standard = re.sub(r"\s+", "", row.get("standard", ""))
        identity = (row.get("contract"), row.get("page"), row.get("number"))
        if None not in identity:
            if identity in seen:
                continue
            seen.add(identity)
        wallet = ("월렛" in compact or "월릿" in compact) and "고액치료" in compact
        if wallet and "입원일당" not in standard and "간병" not in standard:
            amounts[(compact, index)] = [(name + " · 보장 범위 확인", value)]
            continue
        if "암" not in compact + standard or not any(word in compact for word in
                ("주요치료", "직접치료", "치료지원", "통합치료", "항암", "월렛", "월릿")):
            continue
        contract = row.get("contract")
        if "통합암직접치료특약_" in compact:
            family, site = compact.split("_", 1)
            site = re.split(r"[（(]", site)[0]
            if site and not any(word in site for word in ("소액", "유사", "갑상선", "피부")):
                group = (contract, family, value)
                sites.setdefault(group, set()).add(site)
                continue
        # An exact, untruncated name with an explicit frequency can be grouped
        # across contracts. Other rows retain the original amount and conditions.
        explicit = re.search(r"연간?1회|최초1회|1일당|1회당", compact)
        key = (compact, None if explicit and "..." not in name and value else index)
        amounts.setdefault(key, []).append((name, value))
    result = []
    for entries in amounts.values():
        name, value = entries[0]
        if len(entries) > 1:
            name += " · 가입금액 소계"
            value = sum(item[1] for item in entries)
        result.append((name, value))
    for (_, family, value), members in sites.items():
        result.append((family + " · 해당 암군별 (" + "·".join(sorted(members)) + ")", value))
    return result


def fmt(v):
    if v is None:
        return "확인 필요"
    if not v:
        return "0원"
    if v % 1:
        return f"{v:,.2f}".rstrip("0").rstrip(".") + "만원"
    e, r = divmod(int(v), 10000)
    return (
        (f"{e}억 " if e else "") + (f"{r:,}만원" if r else "원")
        if r
        else f"{e}억원"
    )


def coverage_value_reader(m, workbook):
    aliases = dict(AXES)
    aliases.update({"암수술비":"암수술","상해수술비":"상해수술","상해입원의료비":"상해입원(실손)","상해통원의료비":"상해통원(실손)","질병통원의료비":"질병통원(실손)","가족/일상/자녀배상":"일상생활배상책임"})

    def val(k):
        key = aliases.get(k,k) if k not in workbook else k
        row = workbook.get(key)
        # A KB summary may include pharmacy costs in its visit total. Prefer
        # the classified detail if we actually saw a corresponding rider.
        if k in m and not (row and row.get("kb_medical_detail")):
            return amount(m[k]["total"])
        if row and row.get("brief_unknown"):
            return None
        if row and all(isinstance(n, (int, float)) for n in row["values"]):
            return sum(row["values"])
        return None

    return val
