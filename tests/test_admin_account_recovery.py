"""Administrator and login regressions, using only isolated synthetic identities."""
import time
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest
from streamlit.testing.v1 import AppTest

from modules.shared.account_recovery import admin_recover, start_change, finish_change, history
from modules.shared.hwarang_auth import HwarangAuthError, TemporaryPasswordRequired, HwarangAuthService, SupabaseConfig


def bootstrap():
    return {"user_id": "member", "auth_email": "synthetic@example.invalid", "is_active": True,
            "temporary_key": str(uuid4()), "temporary_until": (datetime.now(timezone.utc)+timedelta(days=1)).isoformat()}


def restricted(auth, row):
    auth._workspace_context.return_value = {"profile": {"id": "member", "is_active": True},
                                            "app_access": {"workspace": True}}
    auth._request.return_value = {"access_token": "limited", "refresh_token": "not-retained", "user": {"id": "member"}}
    with pytest.raises(TemporaryPasswordRequired) as exc:
        start_change(auth, row, "member", "Synthetic123")
    return exc.value.challenge


def test_temporary_grant_has_no_business_identity_or_reusable_credentials():
    auth = HwarangAuthService(SupabaseConfig("https://example.invalid", "synthetic", "synthetic"))
    auth._request = Mock()
    auth._workspace_context = Mock()
    auth._complete_workspace_login = Mock()
    row = bootstrap()
    auth._login_bootstrap = Mock(return_value=row)
    grant = restricted(auth, row)
    with pytest.raises(TemporaryPasswordRequired):
        auth.sign_in("member", "Synthetic123")
    auth._complete_workspace_login.assert_not_called()
    assert "profile" not in grant and "refresh_token" not in grant
    assert "Synthetic123" not in str(grant) and row["temporary_key"] not in str(grant)
    assert auth._request.call_args.kwargs["json"]["password"] != "Synthetic123"
    assert 590 < grant["expires_at"] - time.time() <= 600
    with pytest.raises(HwarangAuthError, match="다른 새"):
        finish_change(auth, grant, "Synthetic123")
    auth._login_bootstrap.return_value = bootstrap()
    with pytest.raises(HwarangAuthError, match="만료"):
        finish_change(auth, grant, "NewCredential123")
    assert all(call.args[0] != "PUT" for call in auth._request.call_args_list)


def test_expiry_does_not_allow_a_new_authentication_or_password_write():
    auth = Mock()
    row = bootstrap()
    grant = restricted(auth, row)
    row["temporary_until"] = "2000-01-01T00:00:00+00:00"
    with pytest.raises(HwarangAuthError, match="만료"):
        start_change(auth, row, "member", "Synthetic123")
    auth.sign_out.assert_called_once()
    grant["expires_at"] = 1
    with pytest.raises(HwarangAuthError, match="만료"):
        finish_change(auth, grant, "NewCredential123")
    auth._login_bootstrap.assert_not_called()


@pytest.fixture
def admin():
    auth = Mock()
    auth._require_super_admin.return_value = {"id":"operator", "auth_email":"admin@example.invalid"}
    auth._profile_by_id.return_value = {"id":"member", "login_id":"member", "is_active":True, "auth_email":"member@example.invalid"}
    auth._auth_user_by_id.return_value = {"id":"member", "email":"corrected@example.invalid"}
    state = {"profile":{"id":"operator"}, "access_token":"test-token"}
    args = dict(target="member",request_id=str(uuid4()),action="temporary",login="member",method="대면 확인",
                reason="forgot",admin_password="AdminFixture1",value="FixtureTemp3",confirm="FixtureTemp3")
    return auth,state,args


@pytest.mark.parametrize("change", [
    {"target":"operator"}, {"login":"another"}, {"method":None}, {"reason":"arbitrary user text"},
    {"value":"short"}, {"confirm":"mismatch"}, {"admin_password":""},
    {"value":"AdminFixture1","confirm":"AdminFixture1"}, {"action":"email","value":"name@example.org","confirm":"other"},
])
def test_input_checks_precede_credential_mutation(admin,change):
    auth,state,args = admin
    with pytest.raises(HwarangAuthError):
        admin_recover(auth,state,**{**args,**change})
    auth._request.assert_not_called()


def test_role_revocation_prevents_recovery_and_history(admin):
    auth,state,args = admin
    auth._require_super_admin.side_effect=HwarangAuthError("권한")
    with pytest.raises(HwarangAuthError):
        admin_recover(auth,state,**args)
    with pytest.raises(HwarangAuthError):
        history(auth,state,"member")
    auth._request.assert_not_called()


def test_lost_admin_update_response_is_reconciled_without_second_put(admin):
    auth,state,args=admin
    auth._request.side_effect = [
        {"user":{"id":"operator"},"access_token":"fixture"},
        {"id":args["request_id"],"temporary_key":str(uuid4())},
        HwarangAuthError("transport",code="transport_error"), [{"status":"applied","expires_at":"later"}]]
    assert admin_recover(auth,state,**args)[0]=="success"
    assert sum(c.args[0]=="PUT" for c in auth._request.call_args_list)==1
    assert "FixtureTemp3" not in str(auth._request.call_args_list)
    assert "AdminFixture1" not in str(auth._request.call_args_list[1:])


def test_email_corrected_but_smtp_failed_shows_partial_success(admin):
    auth,state,args = admin
    args.update(action="email",reason="wrong_email",value="corrected@example.invalid",confirm="corrected@example.invalid")
    auth._request.side_effect = [
        {"user":{"id":"operator"},"access_token":"fixture"}, {"id":args["request_id"]},
        {"id":"member"}, [{"status":"applied"}], HwarangAuthError("limit",status=429), [{"status":"applied"}]]
    level,message=admin_recover(auth,state,**args)
    assert level=="warning" and "변경했습니다" in message and "거절" in message
    assert auth._request.call_args.kwargs["json"]=={"mail_status":"failed"}
    assert auth._request.call_args_list[-2].kwargs["json"]=={"email":args["value"]}


def test_resend_never_edits_email_or_password(admin):
    auth,state,args=admin
    args.update(action="resend")
    auth._auth_user_by_id.return_value={"id":"member","email":"member@example.invalid"}
    auth._request.side_effect = [
        {"user":{"id":"operator"},"access_token":"fixture"}, {"id":args["request_id"]},
        {}, [{"status":"applied"}]]
    assert admin_recover(auth,state,**args)[0]=="success"
    assert all(c.args[0]!="PUT" for c in auth._request.call_args_list)
    assert auth._request.call_args_list[2].kwargs["json"]=={"email":"member@example.invalid"}


@pytest.mark.parametrize("mobile", [False,True])
def test_login_cannot_mount_home_or_store_device_before_password_change(mobile):
    script = """
import time
import streamlit as st
import app as workspace
from modules.activity import device
from modules.shared.hwarang_auth import TemporaryPasswordRequired
from unittest.mock import patch
class Auth:
    def sign_in(self,login,password):
        raise TemporaryPasswordRequired({'expires_at': time.time()+500, 'user_id':'member'})
    def sign_out(self,session): pass
def prohibited(*args): raise AssertionError('protected entry before password change')
with (patch.object(device, "enroll", prohibited),
      patch.object(device, "synchronize", lambda *_: None),
      patch.object(workspace, "_render_authorized_workspace", prohibited),
      patch.object(workspace, "auth_service", lambda: Auth())):
    workspace.main()
"""
    at=AppTest.from_string(script,default_timeout=20)
    if mobile:
        at.query_params["view"]="mobile-calendar"
    at.run()
    at.text_input[0].input("member")
    at.text_input[1].input("Synthetic123")
    at.checkbox[0].check()
    next(b for b in at.button if b.label in ("캘린더 로그인","로그인")).click().run()
    assert not at.exception and "hw_temporary_change" in at.session_state
    assert not at.session_state["password_correct"] and not at.session_state["hwarang_auth"]
    assert [t.label for t in at.text_input]==["새 비밀번호","새 비밀번호 확인"]
    at.text_input[0].input("short")
    next(b for b in at.button if b.label=="새 비밀번호 저장").click().run()
    assert at.error and not at.exception
    next(b for b in at.button if b.label=="로그인 화면으로").click().run()
    assert not at.exception and "hw_temporary_change" not in at.session_state
