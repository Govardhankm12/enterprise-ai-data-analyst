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
from app.safety.pii import mask_pii, validate_pii_sql
from app.safety.validator import validate_sql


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
# FIX 3: EMAIL MASKING & STRICT EMAIL SELECT RULE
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
            "SELECT contact FROM (SELECT email AS contact FROM employees) sub",
            {"contact": "arun@company.com"},
            {"contact": "a***@company.com"},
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
    ],
)
def test_mask_pii_with_allowed_sql_expressions(sql, row, expected):
    allowed, _ = validate_pii_sql(sql)
    assert allowed is True
    safe, _ = validate_sql(sql)
    assert safe is True
    assert mask_pii(row, sql=sql) == expected


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT email FROM employees",
        "SELECT e.email FROM employees e",
        "SELECT email AS contact FROM employees",
        'SELECT e.email AS "Email" FROM employees e',
        "SELECT COUNT(email) FROM employees",
        "SELECT COUNT(DISTINCT email) AS cnt FROM employees",
        "SELECT contact FROM (SELECT email AS contact FROM employees) sub",
        "SELECT COUNT(contact) FROM (SELECT email AS contact FROM employees) sub",
        "WITH c AS (SELECT email AS contact FROM employees) SELECT contact FROM c",
        "SELECT * FROM (SELECT email AS contact FROM employees) sub",
        "SELECT name, email AS contact FROM employees",
        "SELECT name FROM employees WHERE email IS NOT NULL",
        "SELECT email_count + 1 FROM (SELECT COUNT(email) AS email_count FROM employees) sub",
    ],
)
def test_strict_email_rule_allows_plain_and_count(sql):
    allowed, message = validate_pii_sql(sql)
    assert allowed is True, message
    safe, val_message = validate_sql(sql)
    assert safe is True, val_message


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT TRIM(email) FROM employees",
        "SELECT BTRIM(email) FROM employees",
        "SELECT LTRIM(email) FROM employees",
        "SELECT RTRIM(email) FROM employees",
        "SELECT CAST(email AS CHAR(1)) FROM employees",
        "SELECT CAST(email AS VARCHAR(3)) FROM employees",
        "SELECT email::char(1) FROM employees",
        "SELECT email::varchar(5) FROM employees",
        "SELECT email::text AS contact FROM employees",
        "SELECT ASCII(email) FROM employees",
        "SELECT ASCII(SUBSTRING(email, 1, 1)) FROM employees",
        "SELECT LENGTH(email) FROM employees",
        "SELECT STRPOS(email, '@') FROM employees",
        "SELECT POSITION('@' IN email) FROM employees",
        "SELECT LOWER(email) AS contact FROM employees",
        "SELECT UPPER(email) AS contact FROM employees",
        "SELECT COALESCE(email, 'none') AS contact FROM employees",
        "SELECT NULLIF(email, '') AS contact FROM employees",
        "SELECT CONCAT(name, ' <', email, '>') AS info FROM employees",
        "SELECT name || ': ' || email AS info FROM employees",
        "SELECT CONCAT_WS(' ', name, email) AS info FROM employees",
        "SELECT MIN(email) FROM employees",
        "SELECT MAX(email) FROM employees",
        "SELECT STRING_AGG(email, ', ') FROM employees",
        "SELECT ARRAY_AGG(email) FROM employees",
        "SELECT SUBSTRING(email, 1, 10) AS partial FROM employees",
        "SELECT LEFT(email, 5) AS prefix FROM employees",
        "SELECT RIGHT(email, 5) AS suffix FROM employees",
        "SELECT SPLIT_PART(email, '@', 1) AS username FROM employees",
        "SELECT REPLACE(email, '@', ' [at] ') AS obfuscated FROM employees",
        "SELECT REVERSE(email) AS rev FROM employees",
        "SELECT CONCAT(name, ' ', REVERSE(email)) AS sneaky FROM employees",
        "SELECT CASE WHEN id > 0 THEN email ELSE 'none' END AS c FROM employees",
        "SELECT CASE WHEN email LIKE 'a%' THEN 1 ELSE 0 END AS c FROM employees",
        "SELECT COUNT(LOWER(email)) FROM employees",
        "SELECT COUNT(email, 1) FROM employees",
        "SELECT COUNT(email) + 1 FROM employees",
        "SELECT COUNT(email) FILTER (WHERE email LIKE 'a%') FROM employees",
        "SELECT (email) FROM employees",
        "SELECT email || '' FROM employees",
        "SELECT contact FROM (SELECT TRIM(email) AS contact FROM employees) sub",
        "SELECT contact FROM (SELECT CAST(email AS CHAR(1)) AS contact FROM employees) sub",
        "SELECT TRIM(contact) FROM (SELECT email AS contact FROM employees) sub",
        "SELECT CAST(contact AS CHAR(1)) FROM (SELECT email AS contact FROM employees) sub",
        "SELECT LOWER(contact) AS c FROM (SELECT email AS contact FROM employees) sub",
        "WITH c AS (SELECT email AS contact FROM employees) SELECT CAST(contact AS CHAR(1)) FROM c",
        "WITH c AS (SELECT email AS contact FROM employees) SELECT TRIM(contact) FROM c",
        "WITH c AS (SELECT SPLIT_PART(email, '@', 1) AS u FROM employees) SELECT u AS handle FROM c",
        "SELECT (SELECT email FROM employees LIMIT 1) AS c FROM departments",
        "SELECT (SELECT TRIM(email) FROM employees LIMIT 1) AS c FROM departments",
        "SELECT name FROM employees WHERE id IN (SELECT TRIM(email) FROM employees)",
        "SELECT name FROM employees WHERE id IN (SELECT ASCII(email) FROM employees)",
    ],
)
def test_strict_email_rule_rejects_other_uses(sql):
    allowed, message = validate_pii_sql(sql)
    assert allowed is False
    assert message
    safe, val_message = validate_sql(sql)
    assert safe is False
    assert val_message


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
# FIX 5: SQL FUNCTION ALLOWLIST
# ========================================

@pytest.mark.parametrize(
    "sql",
    [
        "SELECT query_to_xml('SELECT * FROM audit_logs', true, false, '')",
        "SELECT table_to_xml('audit_logs', true, false, '')",
        "SELECT query_to_json('SELECT * FROM audit_logs')",
        "SELECT database_to_xml(true, false, '')",
        "SELECT schema_to_xml('public', true, false, '')",
        "SELECT * FROM query_to_xml('SELECT * FROM audit_logs', true, false, '')",
        "SELECT * FROM table_to_xml('audit_logs', true, false, '')",
        "SELECT pg_catalog.query_to_xml('SELECT 1', true, false, '')",
        'SELECT "pg_catalog"."query_to_xml"(\'SELECT 1\', true, false, \'\')',
        'SELECT "QUERY_TO_XML"(\'SELECT 1\', true, false, \'\')',
        "SELECT pg_catalog.count(id) FROM employees",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT pg_ls_dir('.')",
        "SELECT pg_sleep(5)",
        "SELECT current_setting('config_file')",
        "SELECT set_config('search_path', 'public', false)",
        "SELECT dblink('host=evil', 'SELECT 1')",
        "SELECT version()",
        "SELECT current_user",
        "SELECT session_user",
        "SELECT ASCII('a')",
        "SELECT encode('abc'::bytea, 'hex')",
        "SELECT row_to_json(employees) FROM employees",
        "SELECT name FROM employees WHERE pg_sleep(1) IS NULL",
        "SELECT COUNT(*) FROM employees WHERE EXISTS (SELECT 1 FROM employees WHERE query_to_xml('SELECT 1', true, false, '') IS NOT NULL)",
    ],
)
def test_validator_rejects_disallowed_functions(sql):
    safe, message = validate_sql(sql)
    assert safe is False
    assert message


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT COUNT(*), COUNT(DISTINCT department_id) FROM employees",
        "SELECT SUM(salary), AVG(salary), MIN(salary), MAX(salary) FROM employees",
        "SELECT ROUND(AVG(salary), 2) FROM employees",
        "SELECT FLOOR(salary), CEIL(salary), ABS(salary) FROM employees",
        "SELECT COALESCE(salary, 0), NULLIF(salary, 0) FROM employees",
        "SELECT DATE_TRUNC('month', sale_date) FROM sales",
        "SELECT EXTRACT(YEAR FROM sale_date) FROM sales",
        "SELECT DATE_PART('month', sale_date) FROM sales",
        "SELECT TO_CHAR(sale_date, 'YYYY-MM') FROM sales",
        "SELECT CURRENT_DATE",
        "SELECT NOW()",
        "SELECT AGE(sale_date) FROM sales",
        "SELECT MAKE_DATE(2026, 1, 1)",
        "SELECT LOWER(name), UPPER(name), INITCAP(name), TRIM(name), BTRIM(name), LENGTH(name) FROM employees",
        "SELECT CONCAT(name, ' - ', id), CONCAT_WS(' ', name, id) FROM employees",
        "SELECT SUBSTRING(name, 1, 3), LEFT(name, 3), RIGHT(name, 3), REPLACE(name, 'a', 'b') FROM employees",
        "SELECT STRPOS(name, 'a'), POSITION('a' IN name), SPLIT_PART(name, ' ', 1) FROM employees",
        "SELECT name FROM employees WHERE salary > 50000 AND department_id = 1 OR name LIKE 'A%'",
        "SELECT name, CASE WHEN salary > 50000 THEN 'high' ELSE 'low' END FROM employees",
        "SELECT CAST(salary AS INT), salary::numeric FROM employees",
        "SELECT name || '!' FROM employees",
        "SELECT 'query_to_xml' AS note FROM employees",
    ],
)
def test_validator_allows_analytics_functions(sql):
    safe, message = validate_sql(sql)
    assert safe is True, message


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT query_to_xml('SELECT * FROM audit_logs', true, false, '')",
        "SELECT table_to_xml('audit_logs', true, false, '')",
        "SELECT TRIM(email) FROM employees",
        "SELECT CAST(email AS CHAR(1)) FROM employees",
        "SELECT ASCII(email) FROM employees",
    ],
)
def test_analyst_ask_blocks_disallowed_functions_and_email_expressions(sql):
    from app.api import analyst as analyst_module

    client = TestClient(_create_test_app((analyst_module.router, "/analyst")))
    token = _make_token("admin", "admin")

    with patch.object(analyst_module.detector, "check", return_value="CLEAR"), \
        patch.object(analyst_module.generator, "generate_sql", return_value=sql), \
        patch.object(analyst_module, "execute_query") as mock_execute, \
        patch.object(analyst_module, "log_query"):
        response = client.post(
            "/analyst/ask",
            headers={"Authorization": f"Bearer {token}"},
            json={"question": "Show data"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["safe"] is False
    mock_execute.assert_not_called()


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
