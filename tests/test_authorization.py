from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.deps import require_roles


def test_admin_can_access_admin_resource():

    admin = SimpleNamespace(role="admin")

    checker = require_roles("admin")

    result = checker(admin)

    assert result is admin


def test_staff_cannot_access_admin_resource():

    staff = SimpleNamespace(role="staff")

    checker = require_roles("admin")

    with pytest.raises(HTTPException) as exc_info:
        checker(staff)

    assert exc_info.value.status_code == 403


def test_staff_can_access_staff_resource():

    staff = SimpleNamespace(role="staff")

    checker = require_roles("admin", "staff")

    result = checker(staff)

    assert result is staff
