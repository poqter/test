"""The new page is lazy and inherits only the existing materials permission."""
from types import SimpleNamespace

from modules.shared.permissions import WORKSPACE_APP_PERMISSION
from modules.shell import app_registry, navigation


def test_product_compare_route_and_role_parity():
    compare = app_registry.APP_BY_ID["product_compare"]
    assert app_registry.home_tools("consult").count(compare.id) == 1
    assert compare.module_path == "modules.consultation.product_comparison"
    assert compare.external_app_key is None
    assert WORKSPACE_APP_PERMISSION[compare.id] == WORKSPACE_APP_PERMISSION["comparison_builder"]
    for permissions in app_registry.ROLE_PERMISSIONS.values():
        assert (compare.id in permissions) == ("comparison_builder" in permissions)


def test_product_compare_declines_stale_and_inactive_sessions(monkeypatch):
    from modules.consultation import product_comparison as page

    state = dict(login_user="Basic", password_correct=True, hw_platform_session_id="fixture",
                 hw_app_access={"workspace": True}, hw_feature_permissions=["workspace.customer_materials"],
                 hwarang_auth={"profile": {"id": "one", "is_active": True}})
    rendered, denied = [], []
    fake = SimpleNamespace(session_state=state, error=denied.append)
    monkeypatch.setattr(page, "st", fake)
    monkeypatch.setattr(navigation, "st", fake)
    monkeypatch.setattr(page, "_component", lambda **kw: rendered.append(kw))
    page.run()
    assert len(rendered) == 1 and set(rendered[0]) == {"default", "key", "rule_scope"}
    state["hw_platform_session_id"] = "new"
    page.run()
    assert rendered[-1]["key"] != rendered[0]["key"]
    assert rendered[-1]["rule_scope"] == rendered[0]["rule_scope"]
    state["hwarang_auth"]["profile"]["id"] = "two"
    page.run()
    assert rendered[-1]["rule_scope"] != rendered[0]["rule_scope"]
    assert len(rendered[-1]["rule_scope"]) == 64
    for name, cleared in (("password_correct", False), ("hw_app_access", {}), ("hw_feature_permissions", []),
                          ("hwarang_auth", {"profile": {"id": "one", "is_active": False}})):
        old = state[name]
        state[name] = cleared
        page.run()
        state[name] = old
    assert len(rendered) == 3 and len(denied) == 4
