import re

import sqlglot
from sqlglot import exp


PII_COLUMNS = {
    "email"
}

EMAIL_PATTERN = re.compile(
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
)

_STATUS_RANK = {
    "none": 0,
    "email": 1,
    "opaque": 2,
}

# Expressions that preserve the full email format (so regex masking
# keeps surrounding text readable while hiding the email address).
# Any other expression wrapping a PII column (e.g. SUBSTRING, LEFT,
# RIGHT, SPLIT_PART, REPLACE, REVERSE) is treated as "opaque" and
# string values are replaced with "***".
_EMAIL_PRESERVING_NODES = (
    exp.Alias,
    exp.Column,
    exp.Lower,
    exp.Upper,
    exp.Initcap,
    exp.Trim,
    exp.Cast,
    exp.TryCast,
    exp.Coalesce,
    exp.Nullif,
    exp.Concat,
    exp.ConcatWs,
    exp.DPipe,
    exp.GroupConcat,
    exp.ArrayAgg,
    exp.Min,
    exp.Max,
    exp.Case,
    exp.If,
    exp.Paren,
    exp.Subquery,
)


def _merge_status(left: str, right: str) -> str:
    return left if _STATUS_RANK[left] >= _STATUS_RANK[right] else right


def _resolve_expression_taint(
    node: exp.Expression | None,
    source_taints: dict[str, dict[str, str]],
    active_sources: dict[str, str],
) -> str:
    if node is None:
        return "none"

    if isinstance(node, exp.Literal):
        return "none"

    if isinstance(node, exp.Alias):
        return _resolve_expression_taint(
            node.this,
            source_taints,
            active_sources,
        )

    if isinstance(node, exp.Column):
        col_name = node.name.lower()
        table_ref = node.table.lower()

        if col_name in PII_COLUMNS:
            return "email"

        if table_ref:
            source_name = active_sources.get(table_ref, table_ref)
            return source_taints.get(source_name, {}).get(col_name, "none")

        status = "none"
        for source_name in set(active_sources.values()):
            source_status = source_taints.get(source_name, {}).get(
                col_name, "none"
            )
            status = _merge_status(status, source_status)
        return status

    if isinstance(node, exp.Subquery):
        sub_taints, _, _ = _analyze_query_taint(
            node.this,
            source_taints,
        )
        status = "none"
        for col_status in sub_taints.values():
            status = _merge_status(status, col_status)
        return status

    if isinstance(node, exp.Case):
        status = "none"
        for if_node in node.args.get("ifs") or []:
            branch_status = _resolve_expression_taint(
                if_node.args.get("true"),
                source_taints,
                active_sources,
            )
            status = _merge_status(status, branch_status)
        default_status = _resolve_expression_taint(
            node.args.get("default"),
            source_taints,
            active_sources,
        )
        return _merge_status(status, default_status)

    if isinstance(node, exp.If):
        true_status = _resolve_expression_taint(
            node.args.get("true"),
            source_taints,
            active_sources,
        )
        false_status = _resolve_expression_taint(
            node.args.get("false"),
            source_taints,
            active_sources,
        )
        return _merge_status(true_status, false_status)

    if isinstance(node, _EMAIL_PRESERVING_NODES):
        status = "none"
        for child in node.iter_expressions():
            child_status = _resolve_expression_taint(
                child,
                source_taints,
                active_sources,
            )
            status = _merge_status(status, child_status)
        return status

    # Any non-preserving expression (e.g. SUBSTRING, SPLIT_PART,
    # REPLACE, REVERSE, LEFT, RIGHT, custom functions).
    # If any child touches a PII column, mark the output opaque.
    for child in node.iter_expressions():
        child_status = _resolve_expression_taint(
            child,
            source_taints,
            active_sources,
        )
        if child_status != "none":
            return "opaque"

    return "none"


def _analyze_query_taint(
    query: exp.Expression,
    outer_source_taints: dict[str, dict[str, str]] | None = None,
) -> tuple[dict[str, str], dict[int, str], bool]:
    source_taints = {
        name: cols.copy()
        for name, cols in (outer_source_taints or {}).items()
    }

    if isinstance(query, exp.Subquery):
        return _analyze_query_taint(query.this, source_taints)

    if isinstance(query, exp.Union):
        left_names, left_pos, left_star = _analyze_query_taint(
            query.this, source_taints
        )
        right_names, right_pos, right_star = _analyze_query_taint(
            query.expression, source_taints
        )
        names = left_names.copy()
        for col_name, status in right_names.items():
            names[col_name] = _merge_status(names.get(col_name, "none"), status)
        positions = left_pos.copy()
        for idx, status in right_pos.items():
            positions[idx] = _merge_status(positions.get(idx, "none"), status)
        return names, positions, (left_star or right_star)

    if not isinstance(query, exp.Select):
        return {}, {}, True

    # Collect CTEs in order so later CTEs can reference earlier ones.
    cte_block = query.args.get("with_")
    if cte_block:
        for cte in cte_block.expressions:
            cte_name = cte.alias_or_name.lower()
            if cte_name:
                cte_taints, _, _ = _analyze_query_taint(
                    cte.this, source_taints
                )
                source_taints[cte_name] = cte_taints

    # Collect active sources in FROM and JOIN clauses.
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
            sub_taints, _, _ = _analyze_query_taint(
                source.this, source_taints
            )
            source_taints[sub_alias] = sub_taints
            active_sources[sub_alias] = sub_alias
        elif isinstance(source, exp.Table):
            table_name = source.name.lower()
            alias = (source.alias or table_name).lower()
            active_sources[table_name] = table_name
            active_sources[alias] = table_name

    name_taints: dict[str, str] = {}
    pos_taints: dict[int, str] = {}
    has_star = False

    for idx, projection in enumerate(query.expressions):
        if isinstance(projection, exp.Star):
            has_star = True
            for source_name in set(active_sources.values()):
                for col_name, status in source_taints.get(
                    source_name, {}
                ).items():
                    name_taints[col_name] = _merge_status(
                        name_taints.get(col_name, "none"), status
                    )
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
                for col_name, status in source_taints.get(
                    source_name, {}
                ).items():
                    name_taints[col_name] = _merge_status(
                        name_taints.get(col_name, "none"), status
                    )
            continue

        status = _resolve_expression_taint(
            projection,
            source_taints,
            active_sources,
        )

        if status != "none":
            pos_taints[idx] = status

            if isinstance(projection, exp.Alias):
                out_name = projection.alias.lower()
                name_taints[out_name] = _merge_status(
                    name_taints.get(out_name, "none"), status
                )
            elif isinstance(projection, exp.Column):
                out_name = projection.name.lower()
                name_taints[out_name] = _merge_status(
                    name_taints.get(out_name, "none"), status
                )
            elif projection.alias_or_name:
                out_name = projection.alias_or_name.lower()
                name_taints[out_name] = _merge_status(
                    name_taints.get(out_name, "none"), status
                )

    return name_taints, pos_taints, has_star


def _get_sql_taints(
    sql: str | None,
) -> tuple[dict[str, str], dict[int, str], bool]:
    if not sql:
        return {}, {}, True

    try:
        tree = sqlglot.parse_one(sql, dialect="postgres")
    except Exception:
        return {}, {}, True

    return _analyze_query_taint(tree)


def mask_email(email):

    if not email or "@" not in email:
        return email

    username, domain = email.split("@", 1)

    if len(username) <= 1:
        masked_username = "*"
    else:
        masked_username = username[0] + "***"

    return masked_username + "@" + domain


def _mask_value(value, status: str = "none"):
    if value is None:
        return None

    if isinstance(value, list):
        return [_mask_value(item, status) for item in value]

    if isinstance(value, dict):
        return {
            key: _mask_value(
                val,
                _merge_status(
                    status,
                    "email" if str(key).lower() in PII_COLUMNS else "none",
                ),
            )
            for key, val in value.items()
        }

    if not isinstance(value, str):
        return value

    if status == "opaque":
        return "***"

    if EMAIL_PATTERN.search(value):
        return EMAIL_PATTERN.sub(
            lambda match: mask_email(match.group(0)),
            value,
        )

    if status == "email" and "@" in value:
        return mask_email(value)

    return value


def mask_pii(row, sql: str | None = None):

    name_taints, pos_taints, has_star = _get_sql_taints(sql)
    masked_row = {}

    for index, (column, value) in enumerate(row.items()):
        col_lower = str(column).lower()
        status = "none"

        if col_lower in PII_COLUMNS:
            status = _merge_status(status, "email")

        if col_lower in name_taints:
            status = _merge_status(status, name_taints[col_lower])

        if not has_star and index in pos_taints:
            status = _merge_status(status, pos_taints[index])

        masked_row[column] = _mask_value(value, status)

    return masked_row