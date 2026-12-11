"""Command-boundary regression: authorisation, conflict and retry behaviour."""
from copy import deepcopy
import pytest
import streamlit as st
from activity_fixture import FakeRecords, UID, OTHER, EVENT
from modules.activity.calendar_service import command
from modules.shared.hwarang_auth import HwarangAuthError

@pytest.fixture
def db(monkeypatch):
 monkeypatch.setattr(st,'session_state',{})
 return FakeRecords()

def payload(**changes):
 return {'seed':'44444444-4444-4444-8444-444444444444','data':dict(day='2026-11-09',title='새 일정',kind='TA',mode='시간 미정',place='',note='',companion=None,support=False,common=False,status='예정',result='') | changes}

def test_repeat_retry_is_idempotent(db):
 a=payload(repeat=True,repeats=3)
 one=command(db,'save',a);two=command(db,'save',a)
 assert one==two
 rows=st.session_state['fixture_events']
 assert len(rows)==4
 assert [r['day'] for r in rows[1:]]==['2026-11-09','2026-11-16','2026-11-23']
 assert len({r['series_id'] for r in rows[1:]})==1

def test_revision_conflict_does_not_overwrite(db):
 a=payload();a.update(id=EVENT,revision=0)
 before=deepcopy(st.session_state['fixture_events'])
 with pytest.raises(HwarangAuthError):command(db,'save',a)
 assert st.session_state['fixture_events']==before

def test_cannot_write_another_person(db):
 st.session_state['fixture_events'][0]['owner']=OTHER
 for op,args in [('save',dict(payload(),id=EVENT,revision=1)),('delete',{'id':EVENT,'revision':1})]:
  with pytest.raises(HwarangAuthError):command(db,op,args)

def test_scope_is_validated_on_server(db):
 db.me['managed']=False
 with pytest.raises(HwarangAuthError):command(db,'load',{'first':'2026-11-01','last':'2026-11-30','member':OTHER})
 with pytest.raises(HwarangAuthError):command(db,'save',payload(common=True))
 with pytest.raises(ValueError):command(db,'load',{'first':'2026-01-01','last':'2026-11-30'})

def test_overlap_requires_matching_confirmation(db):
 a=payload();a['data'].update(day='2026-11-06',mode='시간 지정',start='14:00',end='15:00')
 response=command(db,'save',a);assert response['overlap'];assert len(st.session_state['fixture_events'])==1
 a['overlap']=response['overlap'];assert command(db,'save',a)['id'];assert len(st.session_state['fixture_events'])==2

def test_deleted_event_cannot_be_edited(db):
 command(db,'delete',{'id':EVENT,'revision':1})
 with pytest.raises(HwarangAuthError):command(db,'save',dict(payload(),id=EVENT,revision=1))
 assert not st.session_state['fixture_events']

def test_data_validation(db):
 for patch in [{'title':''},{'mode':'시간 지정','start':'15:00','end':'14:00'},{'repeat':True,'repeats':53},{'follow':'2026-11-01'}]:
  a=payload();a['data'].update(patch)
  with pytest.raises(ValueError):command(db,'save',a)
 assert len(st.session_state['fixture_events'])==1

def test_feedback_permission_and_revision(db):
 db.me['managed']=False
 with pytest.raises(HwarangAuthError):command(db,'review',{'id':EVENT,'revision':1,'message':'확인'})
 db.me['managed']=True
 with pytest.raises(HwarangAuthError):command(db,'review',{'id':EVENT,'revision':0,'message':'확인'})
 command(db,'review',{'id':EVENT,'revision':1,'message':'확인'})
 assert st.session_state['fixture_writes'][-1]['revision']==1

def test_follow_task_and_contract_fields(db):
 seed='44444444-4444-4444-8444-444444444444'
 with pytest.raises(ValueError,match='지원하지 않는 요청'):
  command(db,'task',{'id':EVENT,'seed':seed,'title':'후속 확인','due':'2026-11-09'})
 v={'day':'2026-11-06','insurer':'테스트 보험사','category':'인보험','payment':'월납','amount':120000,'status':'성립','effective':'2026-11-09','product':'테스트 상품','note':'검증'}
 command(db,'contract',{'event':EVENT,'seed':seed,'data':v})
 saved=st.session_state['fixture_writes'][-1]
 assert saved['event']==EVENT and saved['amount']==120000 and saved['effective']=='2026-11-09'
 with pytest.raises(ValueError):command(db,'contract',{'event':EVENT,'seed':seed,'data':dict(v,effective='2026-11-01')})
 st.session_state['fixture_events'][0]['owner']=OTHER
 with pytest.raises(HwarangAuthError):command(db,'contract',{'event':EVENT,'seed':seed,'data':v})


def test_bootstrap_renders_before_event_queries(db):
 from datetime import date
 from modules.activity.calendar_service import bootstrap
 boot=bootstrap(db,date(2026,11,6),date(2026,11,6),'월간',False,None)
 assert boot['events']==[] and boot['ready'] is False
 assert ('GET','sales_events') not in st.session_state.get('fixture_reads',[])
 assert 'recent' not in boot
 with pytest.raises(ValueError):command(db,'recent',{'day':'2026-11-06'})

@pytest.mark.parametrize('editing', [False, True])
@pytest.mark.parametrize('mode,start,end,expected', [
 ('시간 지정','13:00','',('13:00:00',None)),
 ('시간 지정','13:00',None,('13:00:00',None)),
 ('시간 지정','13:00','14:00',('13:00:00','14:00:00')),
 ('시간 미정','','',(None,None)),
 ('종일','13:00','14:00',(None,None)),
])
def test_optional_times_are_nullable_on_create_and_edit(db,editing,mode,start,end,expected):
 a=payload(mode=mode,start=start,end=end)
 if editing:a.update(id=EVENT,revision=1)
 result=command(db,'save',a)
 row=next(r for r in st.session_state['fixture_events'] if r['id']==result['id'])
 assert (row['start_time'],row['end_time'])==expected
 assert row['time_pending']==(mode=='시간 미정')


def test_quick_complete_preserves_fields_and_undo(db):
 before=deepcopy(st.session_state['fixture_events'][0])
 result=command(db,'status',{'id':EVENT,'revision':1,'status':'완료'})
 current=st.session_state['fixture_events'][0]
 assert current['status']=='완료' and result['revision']==2
 assert all(current[k]==v for k,v in before.items() if k not in ('status','revision'))
 command(db,'status',{'id':EVENT,'revision':2,'status':'예정'})
 assert current['status']=='예정'

def test_quick_complete_rejects_other_owner_and_stale_undo(db):
 command(db,'status',{'id':EVENT,'revision':1,'status':'완료'})
 with pytest.raises(HwarangAuthError):command(db,'status',{'id':EVENT,'revision':1,'status':'예정'})
 assert st.session_state['fixture_events'][0]['status']=='완료'
 st.session_state['fixture_events'][0]['owner']=OTHER
 with pytest.raises(HwarangAuthError):command(db,'status',{'id':EVENT,'revision':2,'status':'예정'})

@pytest.mark.parametrize('raw,expected',[('9','09:00:00'),('930','09:30:00'),('14','14:00:00'),('1430','14:30:00'),('14:30','14:30:00')])
def test_auto_time(db,raw,expected):
 result=command(db,'save',payload(auto_time='1',start=raw,end=''))
 row=next(r for r in st.session_state['fixture_events'] if r['id']==result['id'])
 assert row['start_time']==expected and not row['time_pending']

@pytest.mark.parametrize('patch',[{'start':'25'},{'start':'1370'},{'start':'','end':'1500'}])
def test_invalid_auto_time(db,patch):
 with pytest.raises(ValueError):command(db,'save',payload(auto_time='1',**patch))

def test_move_preserves_fields_and_guards_owner_revision(db):
 before=deepcopy(st.session_state['fixture_events'][0])
 result=command(db,'move',{'id':EVENT,'revision':1,'day':'2026-11-10'})
 row=st.session_state['fixture_events'][0]
 assert row['day']=='2026-11-10'
 assert all(row[k]==v for k,v in before.items() if k not in ('day','revision'))
 with pytest.raises(HwarangAuthError):command(db,'move',{'id':EVENT,'revision':1,'day':before['day']})
 command(db,'move',{'id':EVENT,'revision':result['revision'],'day':before['day']})
 row['owner']=OTHER
 with pytest.raises(HwarangAuthError):command(db,'move',{'id':EVENT,'revision':row['revision'],'day':'2026-11-12'})

def test_feedback_crud_author_and_conflict(db):
 command(db,'review',{'id':EVENT,'revision':1,'message':'피드백'})
 r=st.session_state['fixture_reviews'][0]
 args={'id':EVENT,'review':r['id'],'version':1,'message':'수정'}
 r['reviewer']=OTHER
 with pytest.raises(HwarangAuthError):command(db,'review_edit',args)
 r['reviewer']=UID
 command(db,'review_edit',args)
 assert r['message']=='수정' and r['edit_version']==2
 with pytest.raises(HwarangAuthError):command(db,'review_delete',args)
 command(db,'review_delete',{**args,'version':2})
 assert command(db,'detail',{'id':EVENT})['reviews']==[]

def test_fp_branch_summary_has_title_without_detail_access(db,monkeypatch):
 db.me['managed']=False
 st.session_state['fixture_events'][0]['owner']=OTHER
 monkeypatch.setattr(db,'period',lambda *a,**k:[])
 data=command(db,'load',{'first':'2026-11-01','last':'2026-11-30','team':True})
 assert data['events'][0]['short'].startswith('상담 테스트')
 assert data['events'][0]['readable'] is False


def test_followup_time_does_not_replace_original_time(db,monkeypatch):
 from unittest.mock import Mock
 write=Mock();monkeypatch.setattr('modules.activity.calendar_service.write_event',write)
 a=payload(day='2026-11-06',mode='시간 지정',start='14:00',end='15:00',note='기존 메모',status='연기',follow='2026-11-12',follow_start='16:10',follow_end='17:20')
 a.update(id=EVENT,revision=1)
 command(db,'save',a)
 body=write.call_args.args[2]
 assert body['start_time']=='14:00:00' and body['end_time']=='15:00:00'
 assert body['follow_start_time']=='16:10:00' and body['follow_end_time']=='17:20:00'
 assert body['note']=='기존 메모'
 a['data']['follow_end']='15:00'
 with pytest.raises(ValueError):command(db,'save',a)
 assert write.call_count==1


def test_leave_range_is_daily_all_day_and_retry_safe(db):
 a=payload(kind='휴무',title='',mode='시간 지정',start='10:00',end='11:00',leave_end='2026-11-11')
 before=deepcopy(st.session_state['fixture_events'])
 command(db,'save',a);command(db,'save',a)
 rows=st.session_state['fixture_events']
 assert rows[:len(before)]==before
 assert [r['day'] for r in rows[len(before):]]==['2026-11-09','2026-11-10','2026-11-11']
 assert all(r['title']=='휴무' and r['start_time'] is None and not r['time_pending'] for r in rows[len(before):])


def test_leave_range_rejects_reversed_dates(db):
 with pytest.raises(ValueError):command(db,'save',payload(kind='휴무',leave_end='2026-11-08'))
 assert len(st.session_state['fixture_events'])==1

@pytest.mark.parametrize('start,end,other_start,other_end,expected',[
 ('14:30','15:30','14:00','15:00',True),
 ('13:30','14:30','14:00','15:00',True),
 ('13:00','16:00','14:00','15:00',True),
 ('15:00','16:00','14:00','15:00',False),
 ('14:30',None,'14:00','15:00',True),
 ('14:00',None,'14:00',None,True),
 ('14:00','15:00','14:30',None,True),
 ('14:00','15:00',None,None,False),
])
def test_overlap_intervals_and_unknown_end(start,end,other_start,other_end,expected):
 from modules.activity.calendar_service import times_overlap
 assert times_overlap(start,end,other_start,other_end)==expected


def test_companion_partial_overlap_requires_confirmation(db):
 st.session_state['fixture_events'][0]['owner']=OTHER
 a=payload(day='2026-11-06',mode='시간 지정',start='14:30',end='15:30',companion=OTHER)
 warning=command(db,'save',a)
 assert warning['overlap'] and len(st.session_state['fixture_events'])==1
 a['overlap']=warning['overlap']
 assert command(db,'save',a)['id']
 assert len(st.session_state['fixture_events'])==2


def test_contract_retry_verifies_actual_saved_content(db):
 from modules.activity.contracts import create_contract
 body={'id':'44444444-4444-4444-8444-444444444444','amount':100000,'event':EVENT}
 create_contract(db,body)
 assert create_contract(db,body)['amount']==100000
 with pytest.raises(HwarangAuthError,match='입력 내용이 다릅니다'):
  create_contract(db,{**body,'amount':200000})
 assert len(st.session_state['fixture_contracts'])==1
 assert st.session_state['fixture_contracts'][0]['amount']==100000


def test_contract_committed_lost_response_is_reconciled(db,monkeypatch):
 from modules.activity.contracts import create_contract
 original=db.request
 def lost(method,table,*args,**kwargs):
  result=original(method,table,*args,**kwargs)
  if method=='POST' and table=='sales_contracts':raise HwarangAuthError('lost',code='transport_error')
  return result
 monkeypatch.setattr(db,'request',lost)
 body={'id':'44444444-4444-4444-8444-444444444444','amount':100000}
 assert create_contract(db,body)['amount']==100000
 with pytest.raises(HwarangAuthError):create_contract(db,{**body,'amount':200000})


def test_contract_unconfirmed_or_forbidden_never_reports_saved(db,monkeypatch):
 from modules.activity.contracts import create_contract
 monkeypatch.setattr(db,'request',lambda *a,**k:[])
 with pytest.raises(HwarangAuthError,match='확인하지 못했습니다'):
  create_contract(db,{'id':'missing'})
 def denied(*a,**k):raise HwarangAuthError('denied',status=403)
 monkeypatch.setattr(db,'request',denied)
 with pytest.raises(HwarangAuthError,match='denied'):create_contract(db,{'id':'denied'})


def test_detail_defers_closed_contracts(db):
    calls=[]
    request=db.request
    def traced(method,table,*args,**kwargs):
        calls.append(table)
        return request(method,table,*args,**kwargs)
    db.request=traced
    result=command(db,'detail',{'id':EVENT,'lazy_contracts':True})
    assert result['row']['id']==EVENT and result['contracts'] is None
    assert 'sales_contracts' not in calls
    command(db,'detail_contracts',{'id':EVENT})
    assert calls.count('sales_contracts')==1
    st.session_state['fixture_events'][0]['owner']=OTHER
    with pytest.raises(HwarangAuthError):command(db,'detail_contracts',{'id':EVENT})


def test_fast_detail_batches_reads_and_reuses_authorized_branch(db):
    db.fast_calendar=True
    db.branch=db.members.copy()
    row=deepcopy(st.session_state['fixture_events'][0]);calls=[]
    def request(method,table,params=None,body=None,**kwargs):
        calls.append((method,table,body))
        assert table=='rpc/sales_calendar_detail'
        return {'row':row,'reviews':[]}
    db.request=request
    result=command(db,'detail',{'id':EVENT,'lazy_contracts':True})
    assert result['row']==row and result['contracts'] is None
    assert len(calls)==1


def test_empty_day_register_read_and_undo_uses_self(db):
 from modules.activity.calendar_service import empty_day_state
 state=command(db,'empty_day',{})
 assert state['confirmed'] is False and state['has_events'] is False
 args={'day':state['day'],'confirmed':True,'owner':OTHER}
 assert command(db,'save_empty_day',args)['confirmed'] is True
 assert command(db,'save_empty_day',args)['confirmed'] is True
 assert st.session_state['fixture_empty_days']==[{'owner':UID,'day':state['day']}]
 assert command(db,'save_empty_day',dict(args,confirmed=False))['confirmed'] is False
 assert not st.session_state['fixture_empty_days']


@pytest.mark.parametrize('kind',['AP','휴무'])
def test_empty_day_rejects_active_personal_or_leave(db,kind):
 today=command(db,'empty_day',{})['day']
 st.session_state['fixture_events'][0].update(day=today,kind=kind)
 with pytest.raises(ValueError,match='개인 일정 또는 휴무'):
  command(db,'save_empty_day',{'day':today,'confirmed':True})
 assert not st.session_state['fixture_empty_days']


@pytest.mark.parametrize('patch',[{'common':True},{'status':'취소'},{'status':'연기'},{'owner':OTHER}])
def test_empty_day_ignores_common_cancelled_and_other_events(db,patch):
 today=command(db,'empty_day',{})['day']
 st.session_state['fixture_events'][0].update(day=today,**patch)
 assert command(db,'save_empty_day',{'day':today,'confirmed':True})['confirmed']


def test_empty_day_blocks_companion_and_wrong_day_and_verifies_write(db,monkeypatch):
 today=command(db,'empty_day',{})['day']
 with pytest.raises(ValueError,match='날짜'):
  command(db,'save_empty_day',{'day':'not-a-date','confirmed':True})
 with pytest.raises(ValueError,match='등록 여부'):
  command(db,'save_empty_day',{'day':today,'confirmed':'true'})
 st.session_state['fixture_events'][0].update(day=today,owner=OTHER,companion=UID)
 with pytest.raises(ValueError,match='개인 일정 또는 휴무'):
  command(db,'save_empty_day',{'day':today,'confirmed':True})
 st.session_state['fixture_events']=[]
 original=db.request
 def no_save(method,table,*a,**kw):
  if method=='POST' and table=='sales_empty_days':return []
  return original(method,table,*a,**kw)
 monkeypatch.setattr(db,'request',no_save)
 with pytest.raises(HwarangAuthError,match='저장 결과'):
  command(db,'save_empty_day',{'day':today,'confirmed':True})


def test_empty_day_selected_date_does_not_use_today(db):
 today=command(db,'empty_day',{})['day']
 st.session_state['fixture_events'][0].update(day=today)
 for target in ['2027-01-17','2026-01-17']:
  state=command(db,'save_empty_day',{'day':target,'confirmed':True})
  assert state['day']==target and state['confirmed']
  assert command(db,'empty_day',{'day':today})['has_events']
  assert not command(db,'empty_day',{'day':today})['confirmed']
  assert not command(db,'save_empty_day',{'day':target,'confirmed':False})['confirmed']


@pytest.mark.parametrize("member,expected_reads", [(None, 4), (OTHER, 3)])
def test_month_snapshot_reads_only_consumed_summary(db, member, expected_reads):
    command(db, "load", {"first": "2026-11-01", "last": "2026-11-30", "member": member})
    reads = st.session_state["fixture_reads"]
    assert len(reads) == expected_reads
    assert (("POST", "rpc/sales_calendar_days_v2") in reads) == (member is None)


def test_retired_request_rejects_new_fields_but_keeps_existing_request(db):
    with pytest.raises(ValueError, match='지원 요청'):
        command(db, 'save', payload(help='새 요청', support=True))
    row=st.session_state['fixture_events'][0]
    row.update(help='예전 요청',help_recipient=OTHER)
    edit=dict(payload(title='변경한 제목'),id=EVENT,revision=row['revision'])
    command(db,'save',edit)
    edited=st.session_state['fixture_events'][0]
    assert (edited['title'],edited['help'],edited['help_recipient'])==('변경한 제목','예전 요청',OTHER)
