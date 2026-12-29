
import sqlglot
from sqlglot import exp
from sqlalchemy import inspect

from app.database import engine


SENSITIVE_COLUMNS = {
    "salary",
    "email",
    "phone",
    "password",
    "ssn",
    "credit_card",
}

FORBIDDEN_TABLES = {
    "audit_logs",
}

FORBIDDEN_SCHEMAS = {
    "pg_catalog",
    "information_schema",
    "pg_toast",
}


def is_forbidden_table(
    table_name: str,
    schema_name: str = "",
    catalog_name: str = "",
) -> bool:
    normalized_table = (table_name or "").lower()
    normalized_schema = (schema_name or "").lower()
    normalized_catalog = (catalog_name or "").lower()

    if normalized_catalog:
        return True

    if normalized_schema and (
        normalized_schema in FORBIDDEN_SCHEMAS
        or normalized_schema.startswith("pg_")
        or normalized_schema != "public"
    ):
        return True

    if (
        normalized_table in FORBIDDEN_TABLES
        or normalized_table.startswith("pg_")
    ):
        return True

    return False


ROLE_PERMISSIONS = {
    "analyst": {
        "tables": {
            "employees": [
                "id", "name", "email", "department_id"
            ],
            "departments": [
                "id", "name"
            ],
            "projects": [
                "id", "name", "budget", "department_id"
            ],
            "project_assignments": [
                "employee_id", "project_id", "role"
            ],
        }
    },
    "manager": {
        "tables": {
            "employees": [
                "id", "name", "email", "salary", "department_id"
            ],
            "departments": [
                "id", "name"
            ],
            "projects": [
                "id", "name", "budget", "department_id"
            ],
            "project_assignments": [
                "employee_id", "project_id", "role"
            ],
        }
    },
    "admin": {
        "tables": {
            "departments": [
                "id", "name"
            ],
            "employees": [
                "id", "name", "email", "salary", "department_id"
            ],
            "projects": [
                "id", "name", "budget", "department_id"
            ],
            "project_assignments": [
                "employee_id", "project_id", "role"
            ],
        }
    },
}


def get_allowed_tables(role: str):
    if role not in ROLE_PERMISSIONS:
        return {}

    # Copy nested permissions so the global configuration
    # cannot be modified accidentally.
    allowed_tables = {
        table: columns.copy()
        for table, columns
        in ROLE_PERMISSIONS[role]["tables"].items()
    }

    inspector = inspect(engine)

    for table_name in inspector.get_table_names():
        if table_name in allowed_tables:
            continue

        if is_forbidden_table(table_name):
            continue

        # Uploaded/dynamic tables are available to known roles,
        # except for columns matching the sensitive-name blocklist.
        columns = inspector.get_columns(table_name)

        allowed_tables[table_name] = [
            column["name"]
            for column in columns
            if column["name"].lower() not in SENSITIVE_COLUMNS
        ]

    return allowed_tables


def check_table_permission(role: str, table: str):
    if is_forbidden_table(table):
        return False

    return table in get_allowed_tables(role)


def check_column_permission(role: str, table: str, column: str):
    allowed_tables = get_allowed_tables(role)

    if table not in allowed_tables:
        return False

    return column in allowed_tables[table]


def check_sql_permissions(role: str, sql: str):
    if role not in ROLE_PERMISSIONS:
        return False, "Unknown role"

    try:
        tree = sqlglot.parse_one(sql, dialect="postgres")
    except Exception:
        return False, "Unable to parse SQL"

    # This function is a permission check, not a replacement
    # for the SQL safety validator.
    if not isinstance(tree, exp.Query):
        return False, "Only query statements can be permission-checked"

    allowed_tables = get_allowed_tables(role)
    inspector = inspect(engine)

    # ----------------------------------------
    # STEP 1: Check referenced tables and aliases
    # ----------------------------------------

    table_aliases = {}
    referenced_tables = set()

    for table_node in tree.find_all(exp.Table):
        table_name = table_node.name
        schema_name = table_node.db
        catalog_name = table_node.catalog

        if is_forbidden_table(table_name, schema_name, catalog_name):
            display_name = (
                f"{schema_name}.{table_name}" if schema_name else table_name
            )
            if catalog_name:
                display_name = f"{catalog_name}.{display_name}"
            return False, (
                f"Access to table '{display_name}' is not allowed"
            )

        if table_name not in allowed_tables:
            return False, (
                f"Role '{role}' cannot access table '{table_name}'"
            )

        referenced_tables.add(table_name)
        table_aliases[table_name] = table_name

        if table_node.alias:
            table_aliases[table_node.alias] = table_name

    # ----------------------------------------
    # STEP 2: Collect SELECT aliases
    # ----------------------------------------
    # Example:
    # SUM(quantity_sold) AS total_quantity_sold
    #
    # The alias is a calculated output name, not a
    # source column in the database.

    output_aliases = set()

    for select_node in tree.find_all(exp.Select):
        for projection in select_node.expressions:
            if isinstance(projection, exp.Alias):
                output_aliases.add(projection.alias)

    # ----------------------------------------
    # STEP 3: Protect SELECT *
    # ----------------------------------------

    for star in tree.find_all(exp.Star):
        star_table = star.args.get("table")

        if star_table:
            real_table = table_aliases.get(
                star_table, star_table
            )

            tables_to_check = {real_table}
        else:
            tables_to_check = referenced_tables

        for table_name in tables_to_check:
            if table_name not in allowed_tables:
                return False, (
                    f"Role '{role}' cannot access table '{table_name}'"
                )

            actual_columns = {
                column["name"]
                for column in inspector.get_columns(table_name)
            }

            permitted_columns = set(allowed_tables[table_name])

            restricted_columns = actual_columns - permitted_columns

            if restricted_columns:
                return False, (
                    f"Role '{role}' cannot use '*' on table "
                    f"'{table_name}' because it contains restricted columns"
                )

    # ----------------------------------------
    # STEP 4: Check source-column permissions
    # ----------------------------------------

    for column_node in tree.find_all(exp.Column):
        column_name = column_node.name
        table_reference = column_node.table

        if column_name == "*":
            continue

        # A SELECT alias may be referenced in ORDER BY.
        # It must not be treated as a database column.
        if (
            not table_reference
            and column_name in output_aliases
            and column_node.find_ancestor(exp.Order) is not None
        ):
            continue

        if table_reference:
            real_table = table_aliases.get(table_reference)

            if real_table is None:
                return False, (
                    f"Unknown or unauthorized table '{table_reference}'"
                )

            if column_name not in allowed_tables[real_table]:
                return False, (
                    f"Role '{role}' cannot access column "
                    f"'{real_table}.{column_name}'"
                )

        else:
            # Resolve unqualified columns only against tables
            # referenced by this query, not every table in the DB.
            matching_tables = [
                table_name
                for table_name in referenced_tables
                if column_name in allowed_tables[table_name]
            ]

            if not matching_tables:
                return False, (
                    f"Role '{role}' cannot access column '{column_name}'"
                )

            # If the column exists in multiple referenced tables,
            # require the SQL to qualify it explicitly.
            if len(matching_tables) > 1:
                return False, (
                    f"Ambiguous column '{column_name}'. "
                    "Qualify it with its table name or alias."
                )

    return True, "Permission granted"
