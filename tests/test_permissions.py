from app.safety.permissions import check_sql_permissions


# ========================================
# ANALYST TESTS
# ========================================

def test_analyst_can_access_name():

    allowed, message = check_sql_permissions(
        "analyst",
        "SELECT name FROM employees"
    )

    assert allowed is True


def test_analyst_cannot_access_salary():

    allowed, message = check_sql_permissions(
        "analyst",
        "SELECT name, salary FROM employees"
    )

    assert allowed is False


def test_analyst_cannot_use_wildcard_on_employees():

    allowed, message = check_sql_permissions(
        "analyst",
        "SELECT * FROM employees"
    )

    assert allowed is False


# ========================================
# MANAGER TESTS
# ========================================

def test_manager_can_access_salary():

    allowed, message = check_sql_permissions(
        "manager",
        "SELECT name, salary FROM employees"
    )

    assert allowed is True


def test_manager_can_use_wildcard_on_employees():

    allowed, message = check_sql_permissions(
        "manager",
        "SELECT * FROM employees"
    )

    assert allowed is True


# ========================================
# UNKNOWN ROLE
# ========================================

def test_unknown_role_blocked():

    allowed, message = check_sql_permissions(
        "random_user",
        "SELECT name FROM employees"
    )

    assert allowed is False