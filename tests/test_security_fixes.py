from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
import importlib
import sys
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from jose import jwt
import pytest

from app.core.security import ALGORITHM, SECRET_KEY
from app.db.schema_intelligence import get_database_schema
from app.safety.permissions import check_sql_permissions, get_allowed_tables
from app.safety.pii import mask_pii


def _make_token(username: str = "analyst", role: str = "analyst") -> str:
    return jwt.encode(
        {
            "username": username,
            "role": role,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )


def _create_test_app(*routers):
    app = FastAPI()
    for router, prefix in routers:
        app.include_router(router, prefix=prefix)
    return app


def _load_auth_module_with_env(monkeypatch, analyst_pw, manager_pw, admin_pw):
    monkeypatch.setenv("ANALYST_PASSWORD", analyst_pw)
    monkeypatch.setenv("MANAGER_PASSWORD", manager_pw)
    monkeypatch.setenv("ADMIN_PASSWORD", admin_pw)

    sys.modules.pop("app.api.auth", None)
    return importlib.import_module("app.api.auth")


# ========================================
# FIX 1: /api/upload-csv AUTH & PROTECTED TABLES
# ========================================

def test_upload_csv_requires_authentication():
    from app.api.upload import router as upload_router

    client = TestClient(_create_test_app((upload_router, "/api")))

    response = client.post(
        "/api/upload-csv",
        files={"file": ("sales.csv", BytesIO(b"a,b\n1,2\n"), "text/csv")},
    )

    assert response.status_code == 401


def test_upload_csv_rejects_invalid_token():
    from app.api.upload import router as upload_router

    client = TestClient(_create_test_app((upload_router, "/api")))

    response = client.post(
        "/api/upload-csv",
        headers={"Authorization": "Bearer not-a-valid-token"},
        files={"file": ("sales.csv", BytesIO(b"a,b\n1,2\n"), "text/csv")},
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "filename",
    [
        "departments.csv",
        "employees.csv",
        "projects.csv",
        "project_assignments.csv",
        "audit_logs.csv",
        "EMPLOYEES.CSV",
        "Audit-Logs.csv",
        "project__assignments.csv",
        "  departments .csv",
    ],
)
def test_upload_csv_rejects_protected_tables(filename):
    from app.api.upload import router as upload_router

    client = TestClient(_create_test_app((upload_router, "/api")))
    token = _make_token("admin", "admin")

    uploaded_path = Path("data/uploaded.csv")
    original_bytes = uploaded_path.read_bytes() if uploaded_path.exists() else None

    with patch("pandas.DataFrame.to_sql") as mock_to_sql:
        response = client.post(
            "/api/upload-csv",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": (filename, BytesIO(b"id,name\n1,test\n"), "text/csv")},
        )

    assert response.status_code == 400
    body = response.json()
    assert body["success"] is False
    assert "protected table" in body["message"].lower()
    mock_to_sql.assert_not_called()

    if original_bytes is not None:
        assert uploaded_path.read_bytes() == original_bytes


def test_upload_csv_allows_authenticated_non_protected_table(tmp_path):
    from app.api import upload as upload_module

    client = TestClient(_create_test_app((upload_module.router, "/api")))
    token = _make_token("analyst", "analyst")

    mock_conn = MagicMock()
    mock_ctx = MagicMock()
    mock_ctx.__enter__.return_value = mock_conn
    mock_ctx.__exit__.return_value = False

    original_uploaded = Path("data/uploaded.csv")
    original_bytes = (
        original_uploaded.read_bytes() if original_uploaded.exists() else None
    )

    try:
        with patch("pandas.DataFrame.to_sql") as mock_to_sql, patch.object(
            upload_module.engine, "begin", return_value=mock_ctx
        ):
            response = client.post(
                "/api/upload-csv",
                headers={"Authorization": f"Bearer {token}"},
                files={
                    "file": (
                        "custom_sales_test.csv",
                        BytesIO(b"item,amount\nbook,10\n"),
                        "text/csv",
                    )
                },
            )
    finally:
        if original_bytes is not None:
            original_uploaded.write_bytes(original_bytes)

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["table"] == "custom_sales_test"
    mock_to_sql.assert_called_once()


# ========================================
# FIX 2: BLOCK audit_logs AND SYSTEM TABLES FOR ALL ROLES
# ========================================

@pytest.mark.parametrize("role", ["analyst", "manager", "admin"])
def test_allowed_tables_and_schema_exclude_audit_logs_and_pg_tables(role):
    allowed = get_allowed_tables(role)
    assert "audit_logs" not in {t.lower() for t in allowed}
    assert not any(t.lower().startswith("pg_") for t in allowed)

    schema = get_database_schema(role)
    assert "Table: audit_logs" not in schema


@pytest.mark.parametrize("role", ["analyst", "manager", "admin"])
@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM audit_logs",
        "SELECT question FROM audit_logs",
        "SELECT * FROM public.audit_logs",
        'SELECT * FROM "AUDIT_LOGS"',
        "SELECT * FROM pg_catalog.pg_tables",
        "SELECT * FROM information_schema.tables",
        "SELECT * FROM information_schema.columns",
        'SELECT * FROM "INFORMATION_SCHEMA"."TABLES"',
        "SELECT * FROM pg_tables",
        "SELECT * FROM pg_class",
        "SELECT * FROM pg_stat_activity",
        "SELECT * FROM pg_user",
        "SELECT * FROM pg_roles",
        "SELECT * FROM pg_toast.pg_toast_1234",
        "WITH a AS (SELECT question FROM audit_logs) SELECT question FROM a",
        "SELECT name FROM employees WHERE id IN (SELECT id FROM audit_logs)",
        "SELECT name FROM employees WHERE EXISTS (SELECT 1 FROM pg_catalog.pg_tables)",
        "SELECT * FROM employees UNION SELECT question FROM audit_logs",
        "SELECT * FROM other_schema.employees",
        "SELECT * FROM other_db.public.employees",
    ],
)
def test_all_roles_blocked_from_audit_logs_and_system_tables(role, sql):
    allowed, message = check_sql_permissions(role, sql)
    assert allowed is False
    assert message


@pytest.mark.parametrize("role", ["analyst", "manager", "admin"])
@pytest.mark.parametrize(
    "sql",
    [
        "SELECT question FROM audit_logs",
        "SELECT * FROM pg_catalog.pg_tables",
        "SELECT table_name FROM information_schema.tables",
    ],
)
def test_analyst_ask_blocks_audit_logs_and_system_tables_for_all_roles(role, sql):
    from app.api import analyst as analyst_module

    client = TestClient(_create_test_app((analyst_module.router, "/analyst")))
    token = _make_token(role, role)

    with patch.object(analyst_module.detector, "check", return_value="CLEAR"), \
        patch.object(analyst_module.generator, "generate_sql", return_value=sql), \
        patch.object(analyst_module, "execute_query") as mock_execute, \
        patch.object(analyst_module, "log_query"):
        response = client.post(
            "/analyst/ask",
            headers={"Authorization": f"Bearer {token}"},
            json={"question": "Show restricted table"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["safe"] is False
    assert body["permission_denied"] is True
    mock_execute.assert_not_called()


def test_analyst_ask_blocks_corrected_sql_targeting_audit_logs():
    from app.api import analyst as analyst_module

    client = TestClient(_create_test_app((analyst_module.router, "/analyst")))
    token = _make_token("admin", "admin")

    with patch.object(analyst_module.detector, "check", return_value="CLEAR"), \
        patch.object(
            analyst_module.generator,
            "generate_sql",
            return_value="SELECT name FROM employees",
        ), \
        patch.object(
            analyst_module,
            "execute_query",
            side_effect=RuntimeError("db error"),
        ) as mock_execute, \
        patch.object(
            analyst_module.corrector,
            "correct_sql",
            return_value="SELECT question FROM audit_logs",
        ), \
        patch.object(analyst_module, "log_query"):
        response = client.post(
            "/analyst/ask",
            headers={"Authorization": f"Bearer {token}"},
            json={"question": "Show data"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["safe"] is False
    assert body["permission_denied"] is True
    assert mock_execute.call_count == 1


# ========================================
# FIX 3: EMAIL MASKING WITH ALIASES, FUNCTIONS & CONCATENATION
# ========================================

@pytest.mark.parametrize(
    "sql,row,expected",
    [
        (
            "SELECT email AS contact FROM employees",
            {"contact": "arun@company.com"},
            {"contact": "a***@company.com"},
        ),
        (
            'SELECT email AS "Email" FROM employees',
            {"Email": "arun@company.com"},
            {"Email": "a***@company.com"},
        ),
        (
            "SELECT LOWER(email) AS contact FROM employees",
            {"contact": "arun@company.com"},
            {"contact": "a***@company.com"},
        ),
        (
            "SELECT UPPER(email) AS contact FROM employees",
            {"contact": "ARUN@COMPANY.COM"},
            {"contact": "A***@COMPANY.COM"},
        ),
        (
            "SELECT TRIM(email) FROM employees",
            {"btrim": "arun@company.com"},
            {"btrim": "a***@company.com"},
        ),
        (
            "SELECT email::text AS contact FROM employees",
            {"contact": "arun@company.com"},
            {"contact": "a***@company.com"},
        ),
        (
            "SELECT COALESCE(email, 'none') AS contact FROM employees",
            {"contact": "arun@company.com"},
            {"contact": "a***@company.com"},
        ),
        (
            "SELECT COALESCE(email, 'none') AS contact FROM employees",
            {"contact": "none"},
            {"contact": "none"},
        ),
        (
            "SELECT CONCAT(name, ' <', email, '>') AS info FROM employees",
            {"info": "Arun Kumar <arun@company.com>"},
            {"info": "Arun Kumar <a***@company.com>"},
        ),
        (
            "SELECT name || ': ' || email AS info FROM employees",
            {"info": "Arun Kumar: arun@company.com"},
            {"info": "Arun Kumar: a***@company.com"},
        ),
        (
            "SELECT CONCAT_WS(' ', name, email) AS info FROM employees",
            {"info": "Arun Kumar arun@company.com"},
            {"info": "Arun Kumar a***@company.com"},
        ),
        (
            "SELECT STRING_AGG(email, ', ') AS emails FROM employees",
            {"emails": "arun@company.com, priya@company.com"},
            {"emails": "a***@company.com, p***@company.com"},
        ),
        (
            "SELECT ARRAY_AGG(email) AS emails FROM employees",
            {"emails": ["arun@company.com", "priya@company.com"]},
            {"emails": ["a***@company.com", "p***@company.com"]},
        ),
        (
            "SELECT SUBSTRING(email, 1, 10) AS partial FROM employees",
            {"partial": "arun@compa"},
            {"partial": "***"},
        ),
        (
            "SELECT LEFT(email, 5) AS prefix FROM employees",
            {"prefix": "arun@"},
            {"prefix": "***"},
        ),
        (
            "SELECT RIGHT(email, 5) AS suffix FROM employees",
            {"suffix": "y.com"},
            {"suffix": "***"},
        ),
        (
            "SELECT SPLIT_PART(email, '@', 1) AS username FROM employees",
            {"username": "arun"},
            {"username": "***"},
        ),
        (
            "SELECT REPLACE(email, '@', ' [at] ') AS obfuscated FROM employees",
            {"obfuscated": "arun [at] company.com"},
            {"obfuscated": "***"},
        ),
        (
            "SELECT REVERSE(email) AS rev FROM employees",
            {"rev": "moc.ynapmoc@nura"},
            {"rev": "***"},
        ),
        (
            "SELECT CONCAT(name, ' ', REVERSE(email)) AS sneaky FROM employees",
            {"sneaky": "Arun moc.ynapmoc@nura"},
            {"sneaky": "***"},
        ),
        (
            "WITH c AS (SELECT email AS contact FROM employees) SELECT contact FROM c",
            {"contact": "arun@company.com"},
            {"contact": "a***@company.com"},
        ),
        (
            "SELECT * FROM (SELECT email AS contact FROM employees) sub",
            {"contact": "arun@company.com"},
            {"contact": "a***@company.com"},
        ),
        (
            "SELECT LOWER(contact) AS c FROM (SELECT email AS contact FROM employees) sub",
            {"c": "arun@company.com"},
            {"c": "a***@company.com"},
        ),
        (
            "WITH c AS (SELECT SPLIT_PART(email, '@', 1) AS u FROM employees) SELECT u AS handle FROM c",
            {"handle": "arun"},
            {"handle": "***"},
        ),
        (
            "SELECT COUNT(email) AS total FROM employees",
            {"total": 5},
            {"total": 5},
        ),
        (
            "SELECT name, email AS contact FROM employees",
            {"name": "Arun Kumar", "contact": "arun@company.com"},
            {"name": "Arun Kumar", "contact": "a***@company.com"},
        ),
        (
            "SELECT CASE WHEN email LIKE '%@%' THEN name ELSE 'N/A' END AS label FROM employees",
            {"label": "Arun Kumar"},
            {"label": "Arun Kumar"},
        ),
    ],
)
def test_mask_pii_with_sql_expressions(sql, row, expected):
    assert mask_pii(row, sql=sql) == expected


def test_mask_pii_without_sql_still_masks_aliased_email():
    assert mask_pii({"contact": "arun@company.com"}) == {
        "contact": "a***@company.com"
    }


def test_analyst_ask_masks_aliased_email_in_response():
    from app.api import analyst as analyst_module

    client = TestClient(_create_test_app((analyst_module.router, "/analyst")))
    token = _make_token("analyst", "analyst")

    with patch.object(analyst_module.detector, "check", return_value="CLEAR"), \
        patch.object(
            analyst_module.generator,
            "generate_sql",
            return_value="SELECT email AS contact FROM employees",
        ), \
        patch.object(
            analyst_module,
            "execute_query",
            return_value=[{"contact": "arun@company.com"}],
        ), \
        patch.object(analyst_module.explainer, "explain", return_value="ok"), \
        patch.object(analyst_module, "log_query"):
        response = client.post(
            "/analyst/ask",
            headers={"Authorization": f"Bearer {token}"},
            json={"question": "Show employee contacts"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["results"] == [{"contact": "a***@company.com"}]


# ========================================
# FIX 4: DEMO USER PASSWORDS IN ENV VARS
# ========================================

def test_auth_source_has_no_hardcoded_demo_passwords():
    auth_source = Path("app/api/auth.py").read_text(encoding="utf-8")
    assert "analyst123" not in auth_source
    assert "manager123" not in auth_source
    assert "admin123" not in auth_source


def test_auth_raises_when_password_env_vars_missing(monkeypatch):
    auth_module = _load_auth_module_with_env(
        monkeypatch,
        "tmp-analyst-pw",
        "tmp-manager-pw",
        "tmp-admin-pw",
    )

    monkeypatch.delenv("ANALYST_PASSWORD", raising=False)
    monkeypatch.delenv("MANAGER_PASSWORD", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)

    with pytest.raises(RuntimeError) as exc_info:
        auth_module.load_users()

    message = str(exc_info.value)
    assert "ANALYST_PASSWORD" in message
    assert "MANAGER_PASSWORD" in message
    assert "ADMIN_PASSWORD" in message


def test_auth_login_uses_env_var_passwords_only(monkeypatch):
    auth_module = _load_auth_module_with_env(
        monkeypatch,
        "env-analyst-secret",
        "env-manager-secret",
        "env-admin-secret",
    )

    client = TestClient(_create_test_app((auth_module.router, "/auth")))

    # Old hardcoded password must fail
    bad_response = client.post(
        "/auth/login",
        data={"username": "analyst", "password": "analyst123"},
    )
    assert bad_response.status_code == 401

    # Env-var password must succeed
    good_response = client.post(
        "/auth/login",
        data={"username": "analyst", "password": "env-analyst-secret"},
    )
    assert good_response.status_code == 200
    assert good_response.json()["role"] == "analyst"
    assert good_response.json()["access_token"]
