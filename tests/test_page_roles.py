"""The pages switch off what the server refuses for a role (N291): both keep the same lists."""
import re
from pathlib import Path

import pytest

from backend.app.api.v1.gene_panels import PANEL_ADMIN_ROLES
from backend.app.application.patient_erasure import ERASE_ROLES
from backend.app.auth.authorization import CASE_ACCESS_ADMIN_ROLES, CASE_WRITE_ROLES

SOURCE = Path(__file__).parents[1] / "frontend/lib/my-role.ts"


@pytest.mark.skipif(not SOURCE.exists(), reason="the pages are not part of the compiled program")
@pytest.mark.parametrize("name,roles", [("CASE_WRITE_ROLES", CASE_WRITE_ROLES), ("PANEL_ADMIN_ROLES", PANEL_ADMIN_ROLES), ("ERASE_ROLES", ERASE_ROLES),
                                        ("ERASE_ROLES", CASE_ACCESS_ADMIN_ROLES)])
def test_the_page_and_the_server_name_the_same_roles(name, roles):
    listed = re.search(rf"export const {name} = \[(.*?)\]", SOURCE.read_text(encoding="utf-8")).group(1)
    assert set(re.findall(r'"(\w+)"', listed)) == set(roles)
