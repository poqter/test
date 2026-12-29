"""The home may change order, never permission, multiplicity or destination."""
from collections import Counter

from modules.shell.app_registry import APP_BY_ID, home_tools
from modules.shell.workspace_v2 import _home_sections, _matches


def test_all_registry_groups_project_exactly_once():
    groups = ("consult", "compare", "performance", "resources")
    registered = [key for group in groups for key in home_tools(group)]
    sections = {name: keys for _, name, keys in _home_sections(set(APP_BY_ID))}
    assert sections["featured"] == ("analyzer", "product_compare", "contract_image_excel")
    assert sections["compare"] == home_tools("compare")
    assert "quick_calculators" in sections["compare"]
    assert Counter(key for keys in sections.values() for key in keys) == Counter(registered)
    assert len(registered) == len(set(registered))


def test_home_permissions_and_shortcuts():
    assert not list(_home_sections(set()))
    sample = {"quick_calculators", "product_compare", "remodeling"}
    assert [keys for _, _, keys in _home_sections(sample)] == [
        ("product_compare",), ("remodeling",), ("quick_calculators",),
    ]
    assert not _matches("이관", sample)
    assert _matches("상령일", sample)[0][0].id == "quick_calculators"
    assert _matches("이관", {"contract_image_excel"})[0][0].id == "contract_image_excel"
