from decimal import Decimal
from datetime import date, datetime


# ========================================
# VALUE TYPE CHECKS
# ========================================

def is_numeric(value):
    return isinstance(
        value,
        (int, float, Decimal)
    )


def is_date(value):
    return isinstance(
        value,
        (date, datetime)
    )


# ========================================
# HELPER FUNCTIONS
# ========================================

def contains_any(text, words):
    return any(
        word in text
        for word in words
    )


def choose_numeric_column(
    numeric_columns,
    question_lower=""
):
    """
    Choose the most relevant numeric column
    based on the user's question, column names, and common synonyms.
    """
    if not numeric_columns:
        return None

    # 1. Exact or partial column name mentioned directly in the user question
    for column in numeric_columns:
        clean = column.lower().replace("_", " ")
        if clean in question_lower:
            return column
        parts = [p for p in clean.split() if len(p) > 2]
        if any(p in question_lower for p in parts):
            return column

    # 2. Common business synonym groups
    keyword_groups = [
        (
            ["revenue", "sales", "income", "turnover"],
            ["revenue", "sales", "total_revenue", "total_sales"]
        ),
        (
            ["quantity", "units", "sold", "volume", "count"],
            ["quantity", "quantity_sold", "units", "units_sold", "total_quantity", "count"]
        ),
        (
            ["profit", "margin", "earnings"],
            ["profit", "margin", "total_profit"]
        ),
        (
            ["salary", "salaries", "compensation", "pay", "wage"],
            ["salary", "compensation", "pay"]
        ),
        (
            ["cost", "expense", "expenses", "spending", "budget"],
            ["cost", "expense", "expenses", "budget"]
        ),
        (
            ["score", "rating", "rank", "points"],
            ["score", "rating", "points", "rank"]
        )
    ]

    for question_words, column_words in keyword_groups:
        if contains_any(question_lower, question_words):
            for column in numeric_columns:
                column_lower = column.lower()
                if contains_any(column_lower, column_words):
                    return column

    return numeric_columns[0]


def choose_category_column(
    text_columns,
    question_lower=""
):
    """
    Choose the most appropriate categorical column,
    deprioritizing technical IDs, UUIDs, or URLs when descriptive names exist.
    """
    if not text_columns:
        return None

    # Filter out technical identifiers or link columns if descriptive columns exist
    low_priority = {"id", "uuid", "guid", "email", "url", "link"}
    descriptive = [
        col for col in text_columns
        if col.lower() not in low_priority and not col.lower().endswith(("_id", "_uuid", "_code", "_url"))
    ]
    candidates = descriptive if descriptive else text_columns

    # Check if any candidate is directly mentioned in the question
    for col in candidates:
        clean = col.lower().replace("_", " ")
        if clean in question_lower:
            return col
        parts = [p for p in clean.split() if len(p) > 2]
        if any(p in question_lower for p in parts):
            return col

    return candidates[0]


# ========================================
# VISUALIZATION SUGGESTION
# ========================================

def suggest_visualization(
    results,
    question=""
):
    if not results:
        return {
            "chart_type": "table",
            "reason": "No data available for visualization"
        }

    question_lower = question.lower().strip()

    columns = list(results[0].keys())

    numeric_columns = []
    text_columns = []
    date_columns = []

    identifier_columns = {
        "id",
        "employee_id",
        "project_id",
        "department_id",
        "product_id"
    }

    for column in columns:
        values = [
            row.get(column)
            for row in results
            if row.get(column) is not None
        ]

        if any(is_date(value) for value in values):
            date_columns.append(column)
        elif any(is_numeric(value) for value in values):
            if column.lower() not in identifier_columns and not column.lower().endswith("_id"):
                numeric_columns.append(column)
        else:
            text_columns.append(column)

    # Detect ranking intent
    ranking_words = [
        "top", "highest", "lowest", "best", "worst",
        "rank", "ranking", "bottom", "least", "most"
    ]
    is_ranking_query = contains_any(question_lower, ranking_words)

    # ========================================
    # 1. SINGLE METRIC / KPI
    # ========================================
    if (
        len(results) == 1
        and len(numeric_columns) >= 1
        and not text_columns
        and not date_columns
    ):
        value_column = choose_numeric_column(numeric_columns, question_lower)
        return {
            "chart_type": "metric",
            "value_column": value_column,
            "value": results[0].get(value_column),
            "reason": "The query returned a single aggregate metric"
        }

    # ========================================
    # 2. DETAILED RECORD QUERIES
    # ========================================
    detail_phrases = [
        "show all", "show me all", "display all", "list all",
        "all employees", "all projects", "all products",
        "employee details", "product details", "project details",
        "record details", "all records"
    ]

    if contains_any(question_lower, detail_phrases) and not is_ranking_query:
        return {
            "chart_type": "table",
            "reason": "The user requested detailed records"
        }

    # ========================================
    # 3. TIME-BASED SERIES (LINE CHART)
    # ========================================
    if date_columns and numeric_columns:
        value_column = choose_numeric_column(numeric_columns, question_lower)
        if len(results) >= 2:
            return {
                "chart_type": "line",
                "x_axis": date_columns[0],
                "y_axis": value_column,
                "reason": "Time-based data with a numeric value is suitable for a line chart"
            }
        else:
            return {
                "chart_type": "bar",
                "x_axis": date_columns[0],
                "y_axis": value_column,
                "reason": "Single point time metric is displayed as a bar"
            }

    # ========================================
    # 4. DISTRIBUTION / BREAKDOWN (PIE CHART)
    # ========================================
    distribution_words = [
        "distribution", "percentage", "percent", "share",
        "proportion", "breakdown"
    ]

    if (
        text_columns
        and numeric_columns
        and contains_any(question_lower, distribution_words)
        and 2 <= len(results) <= 8
    ):
        cat_column = choose_category_column(text_columns, question_lower)
        value_column = choose_numeric_column(numeric_columns, question_lower)
        return {
            "chart_type": "pie",
            "x_axis": cat_column,
            "y_axis": value_column,
            "reason": "The result represents a categorical distribution share"
        }

    # ========================================
    # 5. CATEGORY + NUMERIC (BAR CHART)
    # ========================================
    if text_columns and numeric_columns:
        cat_column = choose_category_column(text_columns, question_lower)
        value_column = choose_numeric_column(numeric_columns, question_lower)
        return {
            "chart_type": "bar",
            "x_axis": cat_column,
            "y_axis": value_column,
            "is_ranking": is_ranking_query,
            "reason": "Categories are compared using a numeric measure"
        }

    # ========================================
    # 6. DEFAULT TABLE
    # ========================================
    return {
        "chart_type": "table",
        "reason": "The result is best displayed as a tabular view"
    }
