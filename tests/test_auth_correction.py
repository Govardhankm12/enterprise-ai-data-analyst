from jose import jwt
from datetime import datetime, timedelta, timezone

from app.ai.sql_corrector import SQLCorrector
from app.core.security import SECRET_KEY, ALGORITHM, get_current_user


# ========================================
# SQL SELF-CORRECTION TEST
# ========================================

def test_sql_corrector():

    class MockProvider:

        def generate(self, prompt):

            return "SELECT name FROM employees"


    corrector = SQLCorrector(
        MockProvider()
    )

    corrected_sql = corrector.correct_sql(
        "SELECT name FROM employee",
        'relation "employee" does not exist',
        "Table: employees\n- name"
    )

    assert corrected_sql == (
        "SELECT name FROM employees"
    )


# ========================================
# JWT VALID TOKEN TEST
# ========================================

def test_valid_jwt():

    token = jwt.encode(
        {
            "username": "analyst",
            "role": "analyst",
            "exp": datetime.now(timezone.utc)
                   + timedelta(minutes=10)
        },
        SECRET_KEY,
        algorithm=ALGORITHM
    )

    user = get_current_user(token)

    assert user["username"] == "analyst"
    assert user["role"] == "analyst"


# ========================================
# JWT EXPIRED TOKEN TEST
# ========================================

def test_expired_jwt():

    token = jwt.encode(
        {
            "username": "analyst",
            "role": "analyst",
            "exp": datetime.now(timezone.utc)
                   - timedelta(minutes=1)
        },
        SECRET_KEY,
        algorithm=ALGORITHM
    )

    try:

        get_current_user(token)

        assert False, "Expired token should be rejected"

    except Exception as error:

        assert error.status_code == 401


# ========================================
# JWT INVALID TOKEN TEST
# ========================================

def test_invalid_jwt():

    try:

        get_current_user(
            "this-is-not-a-valid-token"
        )

        assert False, "Invalid token should be rejected"

    except Exception as error:

        assert error.status_code == 401