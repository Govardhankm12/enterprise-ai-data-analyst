from app.safety.validator import validate_sql


def test_safe_select():

    safe, message = validate_sql(
        "SELECT name FROM employees;"
    )

    assert safe is True


def test_delete_blocked():

    safe, message = validate_sql(
        "DELETE FROM employees;"
    )

    assert safe is False


def test_update_blocked():

    safe, message = validate_sql(
        "UPDATE employees SET salary = 100000;"
    )

    assert safe is False


def test_multiple_statements_blocked():

    safe, message = validate_sql(
        "SELECT name FROM employees; "
        "DELETE FROM employees;"
    )

    assert safe is False


def test_empty_sql_blocked():

    safe, message = validate_sql("")

    assert safe is False


def test_invalid_sql_blocked():

    safe, message = validate_sql(
        "SELECTTT name FROM employees"
    )

    assert safe is False