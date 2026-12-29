import re

import sqlglot
from sqlglot import exp


# ========================================
# DANGEROUS SQL OPERATIONS
# ========================================

DANGEROUS_EXPRESSIONS = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Alter,
    exp.Create,
    exp.Grant,
    exp.Command,
)


# ========================================
# SQL VALIDATOR
# ========================================

def validate_sql(sql: str):

    # ----------------------------------------
    # Basic validation
    # ----------------------------------------

    if not sql or not sql.strip():
        return False, "Empty SQL query"


    sql = sql.strip()


    # ----------------------------------------
    # Remove SQL comments
    # ----------------------------------------

    sql_without_comments = re.sub(
        r"/\*.*?\*/",
        " ",
        sql,
        flags=re.DOTALL
    )

    sql_without_comments = re.sub(
        r"--[^\n]*",
        " ",
        sql_without_comments
    ).strip()


    if not sql_without_comments:
        return False, "Empty SQL query"


    # ----------------------------------------
    # Parse SQL using SQLGlot
    # ----------------------------------------

    try:

        statements = sqlglot.parse(
            sql_without_comments,
            dialect="postgres"
        )

    except Exception:

        return False, "Invalid SQL syntax"


    # ----------------------------------------
    # Only one statement allowed
    # ----------------------------------------

    if len(statements) != 1:

        return False, (
            "Multiple SQL statements are not allowed"
        )


    tree = statements[0]


    # ----------------------------------------
    # Only SELECT queries allowed
    # ----------------------------------------

    if not isinstance(tree, exp.Select):

        return False, (
            "Only SELECT queries are allowed"
        )


    # ----------------------------------------
    # Check dangerous operations
    # ----------------------------------------

    for node in tree.walk():

        if isinstance(
            node,
            DANGEROUS_EXPRESSIONS
        ):

            return False, (
                f"Forbidden SQL operation: "
                f"{type(node).__name__}"
            )


    # ----------------------------------------
    # Extra keyword protection
    # ----------------------------------------

    dangerous_keywords = [
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "ALTER",
        "TRUNCATE",
        "CREATE",
        "GRANT",
        "REVOKE"
    ]


    for keyword in dangerous_keywords:

        if re.search(
            rf"\b{keyword}\b",
            sql_without_comments,
            re.IGNORECASE
        ):

            return False, (
                f"Forbidden SQL operation: "
                f"{keyword}"
            )


    # ----------------------------------------
    # Query is safe
    # ----------------------------------------

    return True, "SQL is safe"