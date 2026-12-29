import re

import sqlglot
from sqlglot import exp


PII_COLUMNS = {
    "email"
}

EMAIL_PATTERN = re.compile(
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
)


def _is_direct_pii_column(
    node: exp.Expression,
    source_pii_cols: dict[str, set[str]],
    active_sources: dict[str, str],
) -> bool:
    if not isinstance(node, exp.Column):
        return False

    col_name = node.name.lower()
    if col_name in PII_COLUMNS:
        return True

    table_ref = node.table.lower()
    if table_ref:
        source_name = active_sources.get(table_ref, table_ref)
        return col_name in source_pii_cols.get(source_name, set())

    return any(
        col_name in source_pii_cols.get(source_name, set())
        for source_name in set(active_sources.values())
    )


def _expression_references_pii(
    node: exp.Expression | None,
    source_pii_cols: dict[str, set[str]],
    active_sources: dict[str, str],
) -> bool:
    if node is None:
        return False

    if isinstance(node, exp.Column):
        return _is_direct_pii_column(node, source_pii_cols, active_sources)

    if isinstance(node, (exp.Select, exp.Union, exp.Subquery)):
        inner_query = node.this if isinstance(node, exp.Subquery) else node
        ok, _, inner_pii_cols, _, _ = _inspect_query_pii(
            inner_query, source_pii_cols
        )
        # If the inner subquery itself is invalid or outputs any PII column,
        # treat it as referencing PII so scalar subqueries in SELECT are rejected.
        return (not ok) or bool(inner_pii_cols)

    return any(
        _expression_references_pii(child, source_pii_cols, active_sources)
        for child in node.iter_expressions()
    )


def _is_allowed_count_of_pii(
    count_node: exp.Count,
    source_pii_cols: dict[str, set[str]],
    active_sources: dict[str, str],
) -> bool:
    if count_node.expressions:
        return False

    target = count_node.this
    if isinstance(target, exp.Star):
        return True

    if isinstance(target, exp.Column):
        return True

    if isinstance(target, exp.Distinct):
        return (
            len(target.expressions) == 1
            and isinstance(target.expressions[0], exp.Column)
        )

    return not _expression_references_pii(
        target, source_pii_cols, active_sources
    )


def _collect_sources(
    query: exp.Select,
    source_pii_cols: dict[str, set[str]],
) -> tuple[bool, str, dict[str, str], dict[str, set[str]]]:
    local_source_pii = {
        name: cols.copy() for name, cols in source_pii_cols.items()
    }

    cte_block = query.args.get("with_")
    if cte_block:
        for cte in cte_block.expressions:
            cte_name = cte.alias_or_name.lower()
            if not cte_name:
                continue
            ok, msg, cte_pii_cols, _, _ = _inspect_query_pii(
                cte.this, local_source_pii
            )
            if not ok:
                return False, msg, {}, {}
            local_source_pii[cte_name] = cte_pii_cols

    active_sources: dict[str, str] = {}
    from_clause = query.args.get("from_")
    sources = []
    if from_clause and from_clause.this is not None:
        sources.append(from_clause.this)
    for join in query.args.get("joins") or []:
        if join.this is not None:
            sources.append(join.this)

    for source_idx, source in enumerate(sources):
        if isinstance(source, exp.Subquery):
            sub_alias = (source.alias or f"__sub_{source_idx}").lower()
            ok, msg, sub_pii_cols, _, _ = _inspect_query_pii(
                source.this, local_source_pii
            )
            if not ok:
                return False, msg, {}, {}
            local_source_pii[sub_alias] = sub_pii_cols
            active_sources[sub_alias] = sub_alias
        elif isinstance(source, exp.Table):
            table_name = source.name.lower()
            alias = (source.alias or table_name).lower()
            active_sources[table_name] = table_name
            active_sources[alias] = table_name

    return True, "", active_sources, local_source_pii


def _inspect_query_pii(
    query: exp.Expression,
    outer_source_pii: dict[str, set[str]] | None = None,
) -> tuple[bool, str, set[str], set[int], bool]:
    """Validate PII column usage in a query and return plain PII outputs.

    Returns (allowed, message, pii_col_names, pii_col_positions, has_star).
    """
    source_pii = {
        name: cols.copy() for name, cols in (outer_source_pii or {}).items()
    }

    if isinstance(query, exp.Subquery):
        return _inspect_query_pii(query.this, source_pii)

    if isinstance(query, exp.Union):
        ok_l, msg_l, names_l, pos_l, star_l = _inspect_query_pii(
            query.this, source_pii
        )
        if not ok_l:
            return False, msg_l, set(), set(), True
        ok_r, msg_r, names_r, pos_r, star_r = _inspect_query_pii(
            query.expression, source_pii
        )
        if not ok_r:
            return False, msg_r, set(), set(), True
        return (
            True,
            "",
            names_l | names_r,
            pos_l | pos_r,
            star_l or star_r,
        )

    if not isinstance(query, exp.Select):
        return True, "", set(), set(), True

    ok, msg, active_sources, local_source_pii = _collect_sources(
        query, source_pii
    )
    if not ok:
        return False, msg, set(), set(), True

    # Also validate any nested subqueries in WHERE, HAVING, JOIN ON, etc.
    select_ids = {id(expr) for expr in query.expressions}
    for key, value in query.args.items():
        if key in ("expressions", "with_", "from_", "joins"):
            continue
        nodes = value if isinstance(value, list) else [value]
        for node in nodes:
            if not isinstance(node, exp.Expression):
                continue
            for sub in node.find_all(exp.Select):
                sub_ok, sub_msg, _, _, _ = _inspect_query_pii(
                    sub, local_source_pii
                )
                if not sub_ok:
                    return False, sub_msg, set(), set(), True

    # Validate JOIN ON conditions for subqueries.
    for join in query.args.get("joins") or []:
        on_clause = join.args.get("on")
        if isinstance(on_clause, exp.Expression):
            for sub in on_clause.find_all(exp.Select):
                sub_ok, sub_msg, _, _, _ = _inspect_query_pii(
                    sub, local_source_pii
                )
                if not sub_ok:
                    return False, sub_msg, set(), set(), True

    pii_names: set[str] = set()
    pii_positions: set[int] = set()
    has_star = False

    for idx, projection in enumerate(query.expressions):
        if id(projection) not in select_ids:
            continue

        if isinstance(projection, exp.Star):
            has_star = True
            for source_name in set(active_sources.values()):
                pii_names.update(local_source_pii.get(source_name, set()))
            continue

        if isinstance(projection, exp.Column) and projection.name == "*":
            has_star = True
            table_ref = projection.table.lower()
            target_sources = (
                [active_sources.get(table_ref, table_ref)]
                if table_ref
                else list(set(active_sources.values()))
            )
            for source_name in target_sources:
                pii_names.update(local_source_pii.get(source_name, set()))
            continue

        expr = (
            projection.this
            if isinstance(projection, exp.Alias)
            else projection
        )

        # Rule 1: plain column (with or without alias)
        if isinstance(expr, exp.Column):
            if _is_direct_pii_column(expr, local_source_pii, active_sources):
                pii_positions.add(idx)
                if isinstance(projection, exp.Alias):
                    pii_names.add(projection.alias.lower())
                else:
                    pii_names.add(expr.name.lower())
            continue

        # Rule 2: COUNT(plain_column) or COUNT(DISTINCT plain_column)
        if isinstance(expr, exp.Count):
            if _is_allowed_count_of_pii(
                expr, local_source_pii, active_sources
            ):
                continue
            return (
                False,
                "Email column may only be selected directly or inside COUNT()",
                set(),
                set(),
                True,
            )

        # Everything else: reject if it references any PII column directly,
        # through a subquery/CTE alias, or inside a nested subquery.
        if _expression_references_pii(expr, local_source_pii, active_sources):
            return (
                False,
                "Email column may only be selected directly or inside COUNT()",
                set(),
                set(),
                True,
            )

    return True, "", pii_names, pii_positions, has_star


def validate_pii_sql(sql: str) -> tuple[bool, str]:
    if not sql or not sql.strip():
        return False, "Empty SQL query"

    try:
        tree = sqlglot.parse_one(sql, dialect="postgres")
    except Exception:
        return False, "Invalid SQL syntax"

    allowed, message, _, _, _ = _inspect_query_pii(tree)
    if not allowed:
        return False, message

    return True, "PII usage is allowed"


def _get_sql_pii_outputs(sql: str | None) -> tuple[set[str], set[int], bool]:
    if not sql:
        return set(), set(), True

    try:
        tree = sqlglot.parse_one(sql, dialect="postgres")
    except Exception:
        return set(), set(), True

    allowed, _, pii_names, pii_positions, has_star = _inspect_query_pii(tree)
    if not allowed:
        return set(), set(), True

    return pii_names, pii_positions, has_star


def mask_email(email):

    if not email or "@" not in email:
        return email

    username, domain = email.split("@", 1)

    if len(username) <= 1:
        masked_username = "*"
    else:
        masked_username = username[0] + "***"

    return masked_username + "@" + domain


def _mask_value(value, is_pii: bool = False):
    if value is None:
        return None

    if isinstance(value, list):
        return [_mask_value(item, is_pii) for item in value]

    if isinstance(value, dict):
        return {
            key: _mask_value(
                val,
                is_pii or str(key).lower() in PII_COLUMNS,
            )
            for key, val in value.items()
        }

    if not isinstance(value, str):
        return value

    if EMAIL_PATTERN.search(value):
        return EMAIL_PATTERN.sub(
            lambda match: mask_email(match.group(0)),
            value,
        )

    if is_pii and "@" in value:
        return mask_email(value)

    return value


def mask_pii(row, sql: str | None = None):

    pii_names, pii_positions, has_star = _get_sql_pii_outputs(sql)
    masked_row = {}

    for index, (column, value) in enumerate(row.items()):
        col_lower = str(column).lower()
        is_pii = (
            col_lower in PII_COLUMNS
            or col_lower in pii_names
            or (not has_star and index in pii_positions)
        )
        masked_row[column] = _mask_value(value, is_pii)

    return masked_row