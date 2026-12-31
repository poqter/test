"""KB text-PDF adapter. No network, disk persistence or workbook intermediary.

Only the recognized A4 KB detailed-coverage layout is supported. Ambiguous
records are retained for review rather than discarded as absent coverage.
Amounts in coverage records are in 만원; premiums are in 원.
"""
from collections import OrderedDict
from datetime import date
from io import BytesIO
import re
import unicodedata


def norm(value):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(value or "")))


def amount(value):
    text = norm(value).replace(",", "").replace("원", "")
    if text in ("0", "-"):
        return 0
    if not re.fullmatch(r"(?:\d+(?:\.\d+)?억)?(?:\d+(?:\.\d+)?만)?(?:\d+(?:\.\d+)?)?", text) or not text:
        raise ValueError("읽을 수 없는 가입금액: " + str(value))
    total = 0.0
    for unit, factor in (("억", 10000), ("만", 1)):
        match = re.match(r"(\d+(?:\.\d+)?)" + unit, text)
        if match:
            total += float(match[1]) * factor
            text = text[match.end():]
    if text:
        total += float(text) / 10000
    return round(total, 6)


def extract_kb_pdf(content, password=None):
    import pdfplumber
    if not content.startswith(b"%PDF-"):
        raise ValueError("PDF 형식이 아닙니다.")
    contracts = []
    customer = age = source_date = None
    expected_count = None
    matrix = {}
    history = []
    references = {}
    from modules.consultation.kb_tables import comparison, historic_contracts, comparison_targets
    with pdfplumber.open(BytesIO(content), password=password) as document:
        if len(document.pages) > 100:
            raise ValueError("KB PDF는 100쪽 이하만 지원합니다.")
        for page_no, page in enumerate(document.pages, 1):
            # Header inspection avoids extracting every repeated summary table.
            header = page.crop((0, 0, page.width, 65)).extract_text() or ""
            if "기준담보" not in header:
                continue
            person = re.search(r"([^\s]+)\s*님의", header)
            person_age = re.search(r"\((\d+)세", header)
            timestamp = re.search(r"20\d\d-\d\d-\d\d", header)
            if person and person_age:
                if customer and customer != person[1]:
                    raise ValueError("서로 다른 고객의 페이지가 포함되어 있습니다.")
                customer, age = person[1], person_age[1]
            if timestamp:
                if source_date and timestamp[0] != source_date:
                    raise ValueError("조회일이 다른 페이지가 섞여 있습니다.")
                source_date = timestamp[0]
            if "전체 보장현황" in header and expected_count is None:
                # KB count is the first large number in the top summary band.
                band = page.crop((0, 65, page.width, 140)).extract_words()
                nums = [w for w in band if re.fullmatch(r"\d+", w['text'])]
                if nums:
                    expected_count = int(sorted(nums, key=lambda w: (round(w['top']/5), w['x0']))[0]['text'])
            if "전체 담보 진단 현황" in header:
                references.update(comparison_targets(page))
            if "상품별 가입현황" in header:
                comparison(page, matrix)
            if "실효/해지계약현황" in header:
                history.extend(historic_contracts(page))
            if "상품별 가입담보상세" not in header:
                page.close()
                continue
            if abs(page.width - 595) > 2 or abs(page.height - 842) > 2:
                raise ValueError("지원하지 않는 KB 상세담보 페이지 크기입니다.")
            words = page.extract_words()
            def region(x0, y0, x1, y1):
                return " ".join(w['text'] for w in words if x0 <= w['x0'] < x1 and y0 <= w['top'] < y1)
            company = region(30, 75, 350, 96)
            product = region(30, 96, 570, 132)
            continuation = re.search(r"\((\d+)/(\d+)\)\s*$", product)
            product = re.sub(r"\s*\(\d+/\d+\)\s*$", "", product)
            periods = re.search(r"(\d{4}-\d\d-\d\d)~(\d{4}-\d\d-\d\d)", norm(region(100, 155, 400, 180)))
            terms = re.search(r"([^/]*)/(\d+)년/(.*)", norm(region(400, 135, 570, 155)))
            premium_text = norm(region(400, 155, 570, 180))
            premium_match = re.search(r"([\d,]+)원", premium_text)
            # Only explicit payment markers in the premium field count. A rider
            # name containing '납입면제' does not indicate an active waiver.
            completed = bool(re.search(r"(?<!미)(?:납입완료|완납)(?![가-힣])", premium_text))
            waived = bool(re.search(r"(?<!미)납입면제(?:중)?(?![가-힣])", premium_text))
            if not company or not product or not periods or not terms:
                raise ValueError(f"{page_no}쪽 계약 머리글을 인식하지 못했습니다. 기존 엑셀 업로드를 이용하세요.")
            if not premium_match and "보험료미제공" not in premium_text and not (completed or waived):
                raise ValueError(f"{page_no}쪽 보험료를 인식하지 못했습니다.")
            current = dict(company=company, product=product, start=periods[1], end=periods[2],
                           cycle=terms[1], years=int(terms[2]), maturity=terms[3],
                           monthly=int(premium_match[1].replace(',', '')) if premium_match else 0,
                           premium_missing=premium_match is None, fully_paid=completed, payment_waived=waived,
                           pages=[page_no], rows=[], continuation_total=int(continuation[2]) if continuation else 1)
            parties = region(100, 135, 400, 155).split("/", 1)
            if len(parties) == 2:
                current["holder"], current["insured"] = (part.strip() for part in parties)
            if continuation and int(continuation[1]) > 1:
                if not contracts or any(norm(contracts[-1][k]) != norm(current[k]) for k in ('company','product','start','end')):
                    raise ValueError(f"{page_no}쪽의 앞 계약 페이지가 없습니다.")
                current = contracts[-1]
                if int(continuation[1]) != len(current['pages']) + 1:
                    raise ValueError("상세담보 페이지 순서가 맞지 않습니다.")
                current['pages'].append(page_no)
            else:
                contracts.append(current)
            anchors = [w for w in words if 30 <= w['x0'] < 55 and 195 < w['top'] < 790 and w['text'].isdigit()]
            if not anchors:
                raise ValueError(f"{page_no}쪽 상세담보 행을 인식하지 못했습니다.")
            for i, anchor in enumerate(anchors):
                top = anchor['top'] - 2
                bottom = anchors[i+1]['top'] - 2 if i+1 < len(anchors) else min(anchor['top']+25, 790)
                number = int(anchor['text'])
                if number != len(current['rows']) + 1:
                    raise ValueError(f"{page_no}쪽 담보번호 누락 또는 중복이 있습니다.")
                kind = region(55, top, 90, bottom)
                raw = region(90, top, 365, bottom)
                standard = region(365, top, 512, bottom)
                money = region(512, top, 570, bottom)
                if kind not in ('정액', '실손') or not raw or not standard:
                    raise ValueError(f"{page_no}쪽 {number}번 담보 열을 인식하지 못했습니다.")
                current['rows'].append(dict(number=number, kind=kind, raw=raw, standard=standard,
                                            value=amount(money or '-') if kind == '실손' else amount(money),
                                            brief_amount_missing=norm(money) in ("", "-"), page=page_no))
            page.close()
    if not customer or not age or not source_date or (not contracts and expected_count != 0):
        raise ValueError("KB 텍스트 PDF의 고객정보/상세담보를 찾지 못했습니다. 스캔본·요약본은 기존 엑셀을 이용하세요.")
    if expected_count is None or expected_count != len(contracts):
        raise ValueError(f"전체 계약 수({expected_count})와 상세 계약 수({len(contracts)})가 다릅니다. 전체 PDF를 업로드하세요.")
    if any(len(c['pages']) != c['continuation_total'] for c in contracts):
        raise ValueError("상세담보 연속 페이지가 누락되었습니다.")
    return dict(customer_name=customer, age=age, source_date=source_date, contracts=contracts, matrix=matrix, history=history, references=references)


DIRECT = {
    '일반사망':'일반사망',
    '질병사망':'질병사망', '상해사망':'재해(상해)사망', '암진단':'일반암',
    '소액암진단(유사암진단)':'유사암', '고액암진단':'고액암',
    '뇌혈관질환진단':'뇌혈관', '뇌졸중진단':'뇌졸중', '뇌출혈진단':'뇌출혈',
    '허혈성심장질환진단':'허혈성심장질환', '급성심근경색진단':'급성심근경색증',
    '질병수술':'질병수술', '상해수술':'상해수술', '질병종수술':'질병종수술', '상해종수술':'상해종수술',
    '암수술':'암수술', '뇌혈관질환수술':'뇌혈관질환수술', '허혈성심장질환수술':'허혈성심장질환수술',
    '질병입원일당':'질병입원', '상해입원일당':'상해입원', '암입원일당':'암입원',
    '간병인질병입원일당':'간병인지원입원일-질병', '간병인상해입원일당':'간병인지원입원일-상해',
    '질병간호·간병통합서비스사용일당':'질병간호간병통합입원일당',
    '상해간호·간병통합서비스사용일당':'상해간호간병통합입원일당',
    '교통사고처리지원금':'교통사고처리지원금', '교통사고처리지원금(6주미만진단)':'교통사고처리지원금(6주미만)',
    '자동차사고변호사선임비용':'변호사선임비용', '교통사고벌금(대인)':'운전자벌금(대인)',
    '교통사고벌금(대물)':'운전자벌금(대물)', '자동차사고부상위로금':'자동차사고부상위로금',
    '가족생활배상책임':'일상생활배상책임', '일상생활배상책임':'일상생활배상책임',
    '치과치료(보존)':'치아보존치료비', '보철치료(영구치)':'치아보철치료비',
    '골절진단':'골절진단비', '화상진단':'화상진단비', '깁스치료':'깁스치료비',
    '질병통원':'질병통원', '상해통원':'상해통원', '암통원':'암통원', '치과통원':'치과통원',
    '응급실내원비':'응급실내원비', '항암방사선약물치료비':'항암방사선약물치료비',
    '표적항암약물허가치료비':'표적항암약물허가치료비',
    '중증질환(뇌혈관)산정특례대상':'뇌혈관산정특례',
    '중증질환(심장)산정특례대상':'심장질환산정특례',
    '치매진단(경증)':'경증치매',
}


# The four Excel rows distinguish cause and care setting. A pharmacy-only
# rider is traceable in details, but is not a visit limit.
_MEDICAL_CAUSE = re.compile(
    r"^(?:실손(?:의료비)?)?(상해|질병)(?:(?:[+·ㆍᆞ/&,]|및|와|과|또는)(상해|질병))?"
)


def _medical_setting(title):
    inpatient = '입원' in title
    visit = '외래' in title or '통원' in title
    rx = re.search(r'처방|조제|약제', title)
    if inpatient and (visit or rx):
        return '통합'
    if inpatient:
        return '입원'
    if rx:
        # A single integrated outpatient limit and a separate pharmacy row
        # are different. Only the latter is excluded from the visit amount.
        if '외래' in title or re.search(r'통원(?:[+·/]|및)(?:처방|약제)', title):
            return '통원'
        return '처방'
    if '외래' in title:
        return '외래'
    return '통원' if visit else None


def _medical_parts(row):
    """Match a cause plus a care setting, without promoting unrelated riders."""
    if row['kind'] != '실손':
        return None
    standard = norm(row['standard']).replace('(유병자)', '')
    company = norm(row['raw'])
    scope = _MEDICAL_CAUSE.match(standard)
    if not scope and standard not in ('', 'null', '미분류', '실손의료비', '의료비',
                                     '입원의료비', '통원의료비', '외래의료비', '처방조제료'):
        return None
    raw_scope = _MEDICAL_CAUSE.match(company)
    scope = scope or raw_scope
    if not scope:
        return None
    causes = tuple(dict.fromkeys(c for c in scope.groups() if c))
    excluded = r'제외|면책|일당|수술|배상|진단|간병|도수|주사|MRI|자기공명|체외충격파|증식치료'
    if re.search(excluded, standard, re.I):
        return None
    setting = _medical_setting(standard)
    # Some forms use a generic 통원 code for separate visit and pharmacy rows.
    if not setting or setting == '통원':
        compatible = not raw_scope or set(causes) == set(raw_scope.groups()) - {None}
        if compatible and not re.search(excluded, company, re.I):
            raw_setting = _medical_setting(company)
            if not setting or raw_setting in ('처방', '외래'):
                setting = raw_setting
    if not setting and ('의료비' in standard or '포괄' in standard or standard in ('질병+상해', '상해+질병')):
        setting = '통합'
    return (causes, setting) if setting else None


def _medical_targets(parts, value):
    causes, kind = parts
    if kind == '처방':
        return [], '처방조제는 원문에만 보존하고 통원 금액에서 제외'
    settings = {'통합': ('입원', '통원'), '입원': ('입원',)}.get(kind, ('통원',))
    targets = [(cause + setting + '(실손)', value) for cause in causes for setting in settings]
    if kind == '통합':
        return targets, '확인 필요: 입원과 통원의 개별 한도가 구분되지 않음'
    if len(causes) == 2:
        return targets, '질병과 상해에 같은 원문 한도를 표시함. 두 항목 합산 제외'
    return targets, None


def _apply_medical_limits(limits, sums, pending):
    """Pick one explicit amount per contract, cause and setting, regardless of row order."""
    for label, by_kind in limits.items():
        # Where both the summary and the outpatient detail exist, use the visit amount.
        candidates = by_kind.get('외래') or by_kind.get('통원') or by_kind.get('입원')
        if '통합' in by_kind or not candidates or None in candidates or len(candidates) != 1:
            pending.add(label)
        else:
            sums[label] = next(iter(candidates))


def classify(row):
    medical = _medical_parts(row)
    if medical:
        return _medical_targets(medical, row['value'])
    return _classify_other(row)


def _classify_other(row):
    standard = norm(row['standard']).replace('(유병자)', '')
    raw = norm(row['raw'])
    value = row['value']
    if standard == '특정암진단' and re.match(r'^(?:신)?재진단암(?:진단비|담보)', raw):
        return [('이차암(재진단,계속암)', value)], None
    if standard == '고액항암치료비' and '표적항암약물특정표적방사선허가치료' in raw:
        return [('표적항암약물허가치료비', value)], '확인 필요: 약물과 방사선의 세부 지급 한도 확인'
    if standard == '변호사선임비용' and '자동차사고변호사선임비용' in raw:
        return [('변호사선임비용', value)], '확인 필요: 심급별 지급 한도 확인'
    if standard == '장기간병요양진단(1,2급)':
        return [(standard, value)], '확인 필요: 장기요양 급여금과 연금 지급방식 확인'
    if standard == '특정질병진단':
        for key in ('통풍', '대상포진'):
            if re.search(key+r'진단(?:비|특약)',raw):
                return [(key+'진단비',value)], None
    if standard == '치매진단' and raw == '중증치매':
        return [('중증치매',value)], '중증치매 담보: 일시금·분할 지급 여부 확인'
    if standard == '고액항암치료비' and '표적항암약물허가치료' in raw:
        return [('표적항암약물허가치료비',value)], None
    if standard == '응급치료' and '비응급' not in raw:
        return [('응급실내원비',value)], '응급환자 조건의 담보만 반영'
    if standard in ('타인사망교통사고처리지원금','타인부상교통사고처리지원금','중상해교통사고처리지원금'):
        return [('교통사고처리지원금',value)], '확인 필요: 사고 조건별 한도를 단순 합산하지 않음'
    if standard in DIRECT:
        return [(DIRECT[standard], value)], None
    for disease, label in [('상해','재해(상해)장해'),('질병','질병후유장해')]:
        if standard == disease+'후유장해':
            reason = '후유장해 3% 환산: 적용 장해율 확인 필요'
            # Do not include a stated higher threshold in the 3% estimate.
            threshold = re.search(r'\((\d+)[~\-]',raw)
            if threshold and int(threshold[1]) > 3:
                return [(label+'80%이상',value)], '3%보다 높은 최소 장해율: 3% 환산에서 제외'
            return [(label+'3%일경우',round(value*.03,6)), (label+'80%이상',value)], reason
        if standard == disease+'80%이상후유장해':
            return [(label+'80%이상', value)], None
    return [], '기존 분류에 자동 연결하지 않은 담보'


def convert_kb(raw, calculation_month):
    from modules.consultation.analyzer_model import DISPLAY_NAMES, _group_for
    year, month = map(int, calculation_month.split('-'))
    date(year, month, 1)
    if calculation_month < raw['source_date'][:7]:
        raise ValueError('계산 기준월은 PDF 조회월보다 빠를 수 없습니다.')
    contracts, details, issues = [], [], []
    labels = list(DISPLAY_NAMES)
    values = {label: [] for label in labels}
    medical_labels = set()
    for index,c in enumerate(raw['contracts']):
        y,m = map(int,c['start'][:7].split('-'))
        total_count=c['years']*12
        supported_payment = (c['cycle']=='월납' and total_count > 0 and not c['premium_missing']
                             and c['monthly'] > 0 and not c.get('payment_waived'))
        paid_count=min(max((year-y)*12+month-m+1,0),total_count) if supported_payment else 0
        if c['fully_paid'] and supported_payment:
            paid_count=total_count
        known_payment = supported_payment
        contracts.append(dict(company=c['company'],product=c['product'],start=c['start'],
            coverage_period=c['start'].replace('-','.')+'~'+('종신' if c['end'].startswith('9999') else c['end'][:4]),
            payment_count=f'{paid_count}/{total_count}회' if known_payment else '-',
            fully_paid=c['fully_paid'], payment_waived=c.get('payment_waived', False),
            paid_count=paid_count if known_payment else None, total_count=total_count if known_payment else None,
            payment_cycle=(c['cycle'] or '확인 필요')+' / '+(str((y*12+m-1+total_count-1)//12) if known_payment else '확인 필요'),
            monthly=c['monthly'],total=total_count*c['monthly'] if known_payment else 0,
            paid=paid_count*c['monthly'],remaining=(total_count-paid_count)*c['monthly'] if known_payment else 0,
            premium_missing=c['premium_missing'], payment_unknown=not known_payment))
        if not known_payment:
            issues.append(dict(contract=index,label='납입정보',reason='보험료 미제공 또는 납입주기·기간 확인 필요',page=c['pages'][0]))
        sums={label:0 for label in labels}
        pending=set()
        medical_limits = {}
        medical_pages = {}
        for row in c['rows']:
            medical = _medical_parts(row)
            if medical:
                causes, kind = medical
                targets, reason = _medical_targets(medical, row['value'])
                if kind == '처방':
                    for cause in causes:
                        label = cause + '통원(실손)'
                        medical_limits.setdefault(label, {})
                        medical_pages.setdefault(label, row['page'])
                for label, value in targets:
                    medical_pages[label] = row['page']
                    candidates = medical_limits.setdefault(label, {}).setdefault(kind, set())
                    candidates.add(None if row.get('brief_amount_missing') else value)
                details.append(dict(contract=index, **row, targets=[label for label, _ in targets],
                                    reason=reason or '직접 분류', medical_kind=kind,
                                    summary_excluded=kind == '처방'))
                continue
            targets, reason=_classify_other(row)
            for label,value in targets:
                if label in ("상해종수술", "질병종수술"):
                    sums[label] = max(sums[label], value)
                else:
                    sums[label] += value
                if reason and reason.startswith('확인 필요:'):
                    pending.add(label)
            details.append(dict(contract=index,**row,targets=[t[0] for t in targets],reason=reason or '직접 분류'))
            if reason or any(label in ('치아보존치료비',) for label,_ in targets):
                issues.append(dict(contract=index,label=', '.join(t[0] for t in targets) or row['standard'],
                    reason=reason or '서로 다른 지급조건의 담보 합계: 개별 금액 확인',page=row['page']))
        medical_labels.update(medical_limits)
        _apply_medical_limits(medical_limits, sums, pending)
        for label in sorted(pending.intersection(medical_limits)):
            issues.append(dict(contract=index, label=label, reason='확인 필요: 실손 한도 누락, 통합 또는 금액 불일치',
                               page=medical_pages[label]))
        for label in labels:
            values[label].append('확인 필요' if label in pending else round(sums[label],6))
    return dict(customer_name=raw['customer_name'],age=raw['age'],contracts=contracts,
        coverages=[dict(label=k, display=DISPLAY_NAMES[k], group=_group_for(k), values=values[k],
                        **({'kb_medical_detail': True} if k in medical_labels else {})) for k in labels],
        source_date=raw['source_date'],calculation_month=calculation_month,details=details,issues=issues,source_type='kb_pdf', kb=raw)


def parse_kb_pdf(content, calculation_month):
    from modules.shared.runtime_cache import cached, digest_bytes
    import copy
    raw=cached('parse:analyzer:kb', 'kb-report-v4:'+digest_bytes(content),lambda:extract_kb_pdf(content))
    return convert_kb(copy.deepcopy(raw),calculation_month)
