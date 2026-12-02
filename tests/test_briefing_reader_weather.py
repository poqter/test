from datetime import datetime
from zoneinfo import ZoneInfo
import pytest
from modules.briefing.weather import parse_forecast, weather_html, get_weather, _fetch
from modules.briefing.presentation import article_html
from modules.briefing.public_body import public_html

NOW=datetime(2026,10,26,8,0,tzinfo=ZoneInfo('Asia/Seoul'))
DOC='''<div class="dfs-daily-slide" data-date="2026-10-26"><span title="오전 날씨 구름많음"></span><span title="오후 날씨 비"></span><strong>최저 : </strong><span>11℃</span><strong>최고 : </strong><span>19℃</span></div><div class="dfs-daily-slide" data-date="2026-10-27"><span title="오후 날씨 맑음"></span><strong>최저 : </strong><span>8℃</span></div><dt>단기예보(초단기예보 이후 모레까지):</dt><dd>10.26.(월) 05:00</dd>'''

def test_weather_uses_requested_day_and_explicit_issue_time():
    w=parse_forecast(DOC,'1100000000','2026-10-26',now=NOW)
    assert (w['low'],w['high'],w['morning'],w['afternoon'])==(11,19,'구름많음','비')
    assert w['issued_at'].endswith('05:00:00+09:00')
    assert '대표 지점' in w['location_note']
    assert '비·눈' in w['guidance']

def test_weather_fails_closed_on_wrong_day_stale_or_missing_condition():
    for doc,day in [(DOC,'2026-10-25'),(DOC.replace('10.26.(월) 05:00','10.24.(토) 05:00'),'2026-10-26'),(DOC.replace('title="오전 날씨','title="x').replace('title="오후 날씨','title="x'),'2026-10-26')]:
        with pytest.raises(ValueError):parse_forecast(doc,'1100000000',day,now=NOW)

def test_historical_weather_does_not_fetch_current(monkeypatch):
    import modules.briefing.weather as w
    monkeypatch.setattr(w.requests,'get',lambda *a,**k:pytest.fail('historical views must not fetch today'))
    assert get_weather(day='2020-01-01')['reason']=='historical'

def test_weather_failure_is_nonfatal(monkeypatch):
    import modules.briefing.weather as w
    monkeypatch.setattr(w.requests,'get',lambda *a,**k:(_ for _ in ()).throw(w.requests.Timeout()))
    _fetch.cache_clear()
    result=get_weather()
    assert result['status']=='unavailable'
    assert '예보를 불러오지 못했습니다' in weather_html(result)
    _fetch.cache_clear()

def test_cards_escape_text_and_link_title_and_footer():
    row={'title':'<script>bad()</script>','summary':'<img onerror=x>','category':'<b>분류</b>',
         'sources':[{'url':'https://example.com/news','source_name':'신문','published_at':'2026-10-26T07:00:00+09:00'}]}
    markup=article_html(row,lead=True)
    assert '<script>' not in markup and '<img ' not in markup
    assert markup.count('https://example.com/news')==2
    assert 'hw-news lead' in markup and '원문 ↗' in markup
    row['sources'][0]['url']='javascript:alert(1)'
    assert 'javascript:' not in article_html(row)

def test_weather_in_common_header_and_customer_identity_stays():
    w=parse_forecast(DOC,'1100000000','2026-10-26',now=NOW)
    packet={'sender':{'name':'박병선','position':'팀장'},'briefing_date':'2026-10-26','body':{
        'profile_code':'COMBINED','sections':[{'profile_code':'MARKET','profile_label':'경제·금융'},{'profile_code':'NEWS','profile_label':'종합뉴스'}],
        'issues':[],'weather_forecast':w}}
    markup=public_html(packet)
    assert markup.count('data-weather-date=')==1
    assert markup.index('data-weather-date=')<markup.index('role="tablist"')
    assert markup.index('박병선 팀장')<markup.index('role="tabpanel"')
    assert 'ArrowRight' in markup and '서울특별시' in markup


def test_province_fetch_uses_forecast_location_but_preserves_selected_region(monkeypatch):
    from unittest.mock import Mock, MagicMock
    import modules.briefing.weather as w
    response = MagicMock()
    response.status_code = 200
    response.iter_content.return_value = [b'forecast']
    response.__enter__.return_value = response
    request = Mock(return_value=response)
    monkeypatch.setattr(w.requests, 'get', request)
    monkeypatch.setattr(w, 'parse_forecast', lambda doc, region, day, **kw: {'status':'ok','region_code':region,'date':day})
    w._fetch.cache_clear()
    result = w.get_weather('4100000000')
    assert request.call_args.kwargs['params']['code'] == '4111500000'
    assert result['region_code'] == '4100000000'
    w._fetch.cache_clear()


def test_inline_issue_time_uses_short_forecast():
    forecasts = ('초단기예보(현재부터 +6시간까지): <b>10.26.(월) 07:10</b><br />'
                 '단기예보(현재부터 +<span>3</span>일까지): <b>10.26.(월) 05:00</b>')
    doc = DOC.split('<dt>')[0] + forecasts
    weather = parse_forecast(doc, '1100000000', '2026-10-26', now=NOW)
    assert weather['issued_at'].endswith('05:00:00+09:00')


def test_staff_weather_does_not_borrow_afternoon_probability_for_missing_morning():
    from modules.briefing.weather_detail import detailed_html
    doc = DOC.replace('<span title="오전 날씨 구름많음"></span>', '')
    doc = doc.replace('<strong>최저', '<div class="daily-pop-am"><span>-</span></div>'
        '<div class="daily-pop-pm"><span>60%</span></div><strong>최저', 1)
    w = parse_forecast(doc, '1100000000', '2026-10-26', now=NOW)
    assert w['periods'] == [
        {'label': '오전', 'condition': '', 'pop': None},
        {'label': '오후', 'condition': '비', 'pop': 60},
        {'label': '저녁', 'condition': '', 'pop': None},
    ]
    assert '예보 확인 불가' in detailed_html(w)


def test_staff_weather_reads_all_three_periods_from_current_kma_payload():
    from modules.briefing.weather_detail import detailed_html
    import json
    payload = [
        {'date': '2026-10-25', 'items': [{'time': '22시', 'weatherText': '폭설', 'pop': '99'}]},
        {'date': '2026-10-26', 'midtermForecast': True, 'items': [{'time': '22시', 'weatherText': '폭설', 'pop': '99'}]},
        {'date': '2026-10-26', 'weatherAmKo': '구름 많음', 'popAmText': '20',
         'weatherPmKo': '흐림', 'popPmText': '0',
         'items': [{'time': '08시', 'weatherText': '맑음', 'pop': '0'},
                   {'time': '15시', 'weatherText': '눈', 'pop': '95'},
                   {'time': '19시', 'weatherText': '흐림', 'pop': '30'},
                   {'time': '23시', 'weatherText': '약한비', 'pop': '60'},
                   {'time': '0시', 'weatherText': '약한비', 'pop': '80'}]},
        {'date': '2026-10-27', 'items': [{'time': '01시', 'weatherText': '폭설', 'pop': '99'}]},
    ]
    w = parse_forecast(DOC + '<script>const rawDailyItems = ' + json.dumps(payload) + ';</script>',
                       '1100000000', '2026-10-26', now=NOW)
    assert w['periods'] == [
        {'label': '오전', 'condition': '구름 많음', 'pop': 20},
        {'label': '오후', 'condition': '흐림', 'pop': 0},
        {'label': '저녁', 'condition': '약한비', 'pop': 80},
    ]
    markup = detailed_html(w)
    assert '예보 확인 불가' not in markup and '강수 0%' in markup and '강수 80%' in markup


def test_elapsed_forecast_reuses_only_previous_complete_same_day_region():
    from modules.briefing.weather import _published_periods, _retain_available_periods
    _published_periods.cache_clear()
    complete = {'issued_at': '2026-10-26T05:00:00+09:00', 'periods': [
        {'label': '오전', 'condition': '구름 많음', 'pop': 20},
        {'label': '오후', 'condition': '흐림', 'pop': 30},
    ]}
    later = {'issued_at': '2026-10-26T11:00:00+09:00', 'periods': [
        {'label': '오전', 'condition': '', 'pop': None},
        {'label': '오후', 'condition': '비', 'pop': 60},
    ]}
    _retain_available_periods('서울', '2026-10-26', complete)
    result = _retain_available_periods('서울', '2026-10-26', later)
    assert result['periods'] == [complete['periods'][0], later['periods'][1]]
    assert _retain_available_periods('부산', '2026-10-26', later) == later
    assert _retain_available_periods('서울', '2026-10-27', later) == later
    _published_periods.cache_clear()
