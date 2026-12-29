from streamlit.testing.v1 import AppTest
from modules.shared.permissions import default_granted_codes

UI = """
import streamlit as st
from modules.shared.admin_center_ui import render
from modules.shared.permissions import PERMISSIONS
class Auth:
    def _require_super_admin(self, actor): assert actor=='owner'
    def admin_reference_data(self, actor):
        return {"permissions":[dict(permission_code=p.code,display_name=p.display_name,app_code=p.app_code)
                for p in PERMISSIONS if p.code != 'academy.simulator']}
    def admin_user_snapshot(self, actor, uid):
        return dict(profile=dict(id=uid,role='user',is_active=True),
                    feature_permissions=['workspace.contract_image_excel','workspace.remodeling'],
                    app_access={'workspace':True,'calculator':True,'academy':True})
    def _request(self,method,path,**kw):
        if path.endswith('profiles_admin_view'):
            return [dict(user_id=k, display_name=k, system_role_code='super_admin' if k=='owner' else 'user',is_active=k!='off')
                    for k in ('owner','a','b','off')]
        assert kw.get('admin') and method=='POST'
        d=kw['json']
        st.session_state['calls'] = st.session_state.get('calls',[])+[d]
        assert d['p_actor']=='owner'
        if path.endswith('/admin_save_workspace_access'):
            return True
        assert path.endswith('/admin_workspace_bulk_access')
        return dict(before={uid:{k:True for k in d['p_patch']} for uid in d['p_targets']},patch=d['p_patch'],
                    changed_users=len(d['p_targets']),changes=len(d['p_targets']),applied=d['p_expected'] is not None)
st.session_state.update(login_profile={'id':'owner','role':'super_admin'},hw_admin_center_page='access')
render(Auth())
"""

def button(app,label):
    return next(b for b in app.button if b.label==label)


def test_workspace_default_excludes_publication():
    assert 'workspace.briefing_manage' not in default_granted_codes()
    for k in ('contract_image_excel','comparison_tools','remodeling','performance_management'):
        assert 'workspace.'+k in default_granted_codes()


def test_individual_access_review_does_not_touch_profile_or_other_grants():
    app=AppTest.from_string(UI).run()
    app.selectbox[0].select('a').run()
    assert not app.exception
    assert sum(t.label=='이관 DB정리' for t in app.toggle)==1
    next(t for t in app.toggle if t.label=='이관 DB정리').set_value(False)
    button(app,'권한 변경 검토').click().run()
    assert not app.exception and 'calls' not in app.session_state
    button(app,'검토한 권한 저장').click().run()
    assert not app.exception
    assert app.session_state['calls']==[dict(p_actor='owner',p_target='a',p_before={'workspace.contract_image_excel':True},
                                             p_after={'workspace.contract_image_excel':False})]


def test_bulk_permissions_only_selected_accounts_and_features():
    app=AppTest.from_string(UI).run()
    app.segmented_control[0].set_value('여러 명').run()
    assert app.multiselect[0].options==['a','b']
    app.multiselect[0].set_value(['a','b']).run()
    assert not app.exception
    assert all(s.value=='변경 안 함' for s in app.selectbox)
    next(s for s in app.selectbox if s.label=='이관 DB정리').select('제한')
    button(app,'일괄 변경 미리보기').click().run()
    assert not app.exception
    first=app.session_state['calls'][0]
    assert first['p_expected'] is None and first['p_patch']=={'workspace.contract_image_excel':False}
    assert first['p_targets']==['a','b']
    button(app,'2명에게 2건 적용').click().run()
    assert not app.exception
    assert len(app.session_state['calls'])==2
    assert app.session_state['calls'][1]['p_expected']['before']=={uid:{'workspace.contract_image_excel':True} for uid in ('a','b')}


def test_bulk_change_selection_invalidates_confirmation():
    app=AppTest.from_string(UI).run()
    app.segmented_control[0].set_value('여러 명').run()
    app.multiselect[0].set_value(['a','b']).run()
    next(s for s in app.selectbox if s.label=='이관 DB정리').select('제한')
    button(app,'일괄 변경 미리보기').click().run()
    app.multiselect[0].set_value(['b']).run()
    assert not app.exception and not any('건 적용' in b.label for b in app.button)
    assert len(app.session_state['calls'])==1 and app.session_state['calls'][0]['p_expected'] is None

