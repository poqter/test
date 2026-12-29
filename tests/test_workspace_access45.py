from types import SimpleNamespace

import pytest

from modules.shell import app_registry, navigation
from modules.shared.access_grid import checked_changes, columns
from modules.shared.permissions import WORKSPACE_MENUS, REVIEW_PERMISSION, LEGACY_WORKSPACE_GROUPS


def test_every_enabled_menu_has_an_independent_route_check(monkeypatch):
    ids = {k for k, item in app_registry.APP_BY_ID.items() if item.enabled}
    assert len(ids) == len(set(WORKSPACE_MENUS.values())) == 23
    assert ids == WORKSPACE_MENUS.keys()
    assert not set(WORKSPACE_MENUS.values()).intersection(LEGACY_WORKSPACE_GROUPS)
    assert {m["code"] for m in columns() if m["locked"]} == {REVIEW_PERMISSION}
    state = dict(password_correct=True, hwarang_auth={"profile": {"id": "u", "role": "super_admin", "is_active": True}})
    monkeypatch.setattr(navigation, "st", SimpleNamespace(session_state=state))
    for route, code in WORKSPACE_MENUS.items():
        state["hw_app_access"] = dict(workspace=True, academy=True, calculator=code != "app.calculator")
        state["hw_feature_permissions"] = set(WORKSPACE_MENUS.values()).union(LEGACY_WORKSPACE_GROUPS) - {code}
        assert set(navigation.allowed_ids("Admin")) == ids - {route}, route
    state["hw_app_access"]["academy"] = False
    state["hw_feature_permissions"] = set(WORKSPACE_MENUS.values())
    assert "insurance_cbt" not in navigation.allowed_ids("Admin")


def test_grid_validates_each_staff_cell_before_rpc():
    code = WORKSPACE_MENUS["product_compare"]
    users = [dict(uid="a", permissions=[code]), dict(uid="b", permissions=[])]
    one = dict(uid="a", before={code: True}, after={code: False})
    two = dict(uid="b", before={code: False}, after={code: True})
    assert checked_changes([one, two], users) == 2
    for candidate in [[], [one, one], [dict(one, uid="b")], [dict(two, uid="missing")],
                      [dict(one, after={code: 0})], [dict(two, after={code: False})],
                      [dict(two, role="admin")], [dict(two, before={})]]:
        with pytest.raises(ValueError):
            checked_changes(candidate, users)
    for protected in ("workspace.briefing_manage", REVIEW_PERMISSION, "app.workspace", "app.academy"):
        with pytest.raises(ValueError):
            checked_changes([dict(uid="b", before={protected: False}, after={protected: True})], users)

