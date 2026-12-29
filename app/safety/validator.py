import re

import sqlglot
from sqlglot import exp

from app.safety.pii import validate_pii_sql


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
# ALLOWED SQL FUNCTIONS
# ========================================

ALLOWED_FUNCTION_TYPES = (
    # Structural SQL expressions that subclass exp.Func in sqlglot
    exp.And,
    exp.Or,
    exp.Xor,
    exp.Exists,
    exp.Case,
    exp.If,
    exp.Cast,
    # Aggregates
    exp.Count,
    exp.Sum,
    exp.Avg,
    exp.Min,
    exp.Max,
    exp.GroupConcat,
    # Numeric / rounding
    exp.Round,
    exp.Floor,
    exp.Ceil,
    exp.Abs,
    exp.Trunc,
    exp.Greatest,
    exp.Least,
    # Null handling
    exp.Coalesce,
    exp.Nullif,
    # Date / time
    exp.TimestampTrunc,
    exp.DateTrunc,
    exp.Extract,
    exp.TimeToStr,
    exp.StrToDate,
    exp.StrToTime,
    exp.CurrentDate,
    exp.CurrentTimestamp,
    exp.DateDiff,
    exp.DateAdd,
    exp.DateSub,
    # Basic string functions
    exp.Lower,
    exp.Upper,
    exp.Initcap,
    exp.Trim,
    exp.Length,
    exp.Concat,
    exp.ConcatWs,
    exp.Substring,
    exp.Left,
    exp.Right,
    exp.Replace,
    exp.StrPosition,
    exp.SplitPart,
)

# Anonymous SQL functions in sqlglot allowed for analytics.
# Schema-qualified calls (e.g. pg_catalog.age) are rejected separately.
ALLOWED_ANONYMOUS_FUNCTIONS = {
    "age",
    "btrim",
    "make_date",
}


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
    # Check SQL function allowlist
    # ----------------------------------------

    for func_node in tree.find_all(exp.Func):

        if isinstance(func_node.parent, exp.Dot):

            func_name = (
                func_node.name
                if isinstance(func_node, exp.Anonymous)
                else func_node.sql_name()
            )

            return False, (
                f"Schema-qualified SQL function is not allowed: {func_name}"
            )

        if isinstance(func_node, exp.Anonymous):

            if func_node.name.lower() not in ALLOWED_ANONYMOUS_FUNCTIONS:

                return False, (
                    f"SQL function is not allowed: {func_node.name}"
                )

            continue

        if not isinstance(func_node, ALLOWED_FUNCTION_TYPES):

            return False, (
                f"SQL function is not allowed: {func_node.sql_name()}"
            )


    # ----------------------------------------
    # Check strict PII column usage
    # ----------------------------------------

    pii_allowed, pii_message = validate_pii_sql(sql_without_comments)

    if not pii_allowed:

        return False, pii_message


    # ----------------------------------------
    # Query is safe
    # ----------------------------------------

    return True, "SQL is safe"