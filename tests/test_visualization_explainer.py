from datetime import date
from decimal import Decimal

from app.analytics.visualization import (
    suggest_visualization,
    choose_category_column,
    choose_numeric_column,
)
from app.analytics.explainer import ResultExplainer


# ========================================
# VISUALIZATION TESTS
# ========================================

def test_suggest_metric_for_single_aggregate():
    results = [{"total_revenue": 1975539}]
    viz = suggest_visualization(results, "What is the total revenue?")
    assert viz["chart_type"] == "metric"
    assert viz["value_column"] == "total_revenue"
    assert viz["value"] == 1975539


def test_suggest_bar_for_category_comparison():
    results = [
        {"department": "Engineering", "salary": 95000},
        {"department": "Sales", "salary": 82000},
        {"department": "HR", "salary": 68000},
    ]
    viz = suggest_visualization(results, "Show average salary by department")
    assert viz["chart_type"] == "bar"
    assert viz["x_axis"] == "department"
    assert viz["y_axis"] == "salary"


def test_suggest_ranking_bar_flag():
    results = [
        {"name": "Alice", "salary": 100000},
        {"name": "Bob", "salary": 90000},
        {"name": "Charlie", "salary": 80000},
    ]
    viz = suggest_visualization(results, "Show top 3 employees by salary")
    assert viz["chart_type"] == "bar"
    assert viz.get("is_ranking") is True
    assert viz["x_axis"] == "name"
    assert viz["y_axis"] == "salary"


def test_suggest_line_for_time_series():
    results = [
        {"sale_date": date(2026, 1, 1), "revenue": 15000},
        {"sale_date": date(2026, 2, 1), "revenue": 22000},
        {"sale_date": date(2026, 3, 1), "revenue": 18000},
    ]
    viz = suggest_visualization(results, "Show monthly revenue trend")
    assert viz["chart_type"] == "line"
    assert viz["x_axis"] == "sale_date"
    assert viz["y_axis"] == "revenue"


def test_suggest_pie_for_small_distribution():
    results = [
        {"category": "Produce", "sales": 4000},
        {"category": "Dairy", "sales": 3000},
        {"category": "Bakery", "sales": 2000},
    ]
    viz = suggest_visualization(results, "Show revenue breakdown by category")
    assert viz["chart_type"] == "pie"
    assert viz["x_axis"] == "category"
    assert viz["y_axis"] == "sales"


def test_suggest_bar_for_large_distribution_instead_of_crowded_pie():
    results = [
        {"category": f"Cat_{i}", "sales": 100 * i}
        for i in range(12)
    ]
    viz = suggest_visualization(results, "Show distribution of sales across categories")
    # > 8 categories should use bar for readability, not pie
    assert viz["chart_type"] == "bar"


def test_category_selection_ignores_technical_id():
    text_cols = ["employee_id", "full_name", "email"]
    cat = choose_category_column(text_cols, "show employee salaries")
    assert cat == "full_name"


def test_numeric_selection_matches_question_words():
    numeric_cols = ["employee_id", "hours_worked", "overtime_pay"]
    col = choose_numeric_column(numeric_cols, "Show total hours worked by project")
    assert col == "hours_worked"


# ========================================
# EXPLAINER TESTS
# ========================================

class MockProvider:
    def __init__(self, response=""):
        self.response = response

    def generate(self, prompt):
        return self.response


def test_explainer_parses_markdown_bold_headings():
    raw_response = (
        "**Answer**: Priya has the highest salary at 92,000.\n"
        "**Records**: 3 records returned.\n"
        "**Key Findings**: Salary ranges from 78,000 to 92,000. Engineering is highest.\n"
        "**Takeaway**: Engineering compensation leads all departments."
    )
    explainer = ResultExplainer(MockProvider(raw_response))
    result = explainer.explain("Who has the highest salary?", [{"name": "Priya", "salary": 92000}], {})
    assert "Answer: Priya has the highest salary at 92,000." in result
    assert "Records: 3 records returned." in result
    assert "Key Findings: Salary ranges from 78,000 to 92,000. Engineering is highest." in result
    assert "Takeaway: Engineering compensation leads all departments." in result


def test_explainer_fallback_single_aggregate():
    explainer = ResultExplainer(MockProvider(None))  # Will trigger fallback
    results = [{"total_revenue": 1975539}]
    analysis = {
        "row_count": 1,
        "numeric_columns": {
            "total_revenue": {"min": 1975539, "max": 1975539, "average": 1975539}
        }
    }
    result = explainer.explain("What is the total revenue?", results, analysis)
    assert "Answer: The calculated Total Revenue is 1,975,539." in result
    assert "Records: 1 record returned." in result
    assert "Key Findings: The aggregate Total Revenue evaluates to 1,975,539." in result


def test_explainer_fallback_multi_row():
    explainer = ResultExplainer(MockProvider(None))  # Will trigger fallback
    results = [
        {"name": "Alice", "salary": 100000},
        {"name": "Bob", "salary": 80000},
    ]
    analysis = {
        "row_count": 2,
        "numeric_columns": {
            "salary": {"min": 80000, "max": 100000, "average": 90000}
        }
    }
    result = explainer.explain("Show employee salaries", results, analysis)
    assert "Answer: The query returned 2 records matching your request." in result
    assert "Records: 2 records returned." in result
    assert "Salary ranges from 80,000 to 100,000" in result


def test_explainer_empty_results():
    explainer = ResultExplainer(MockProvider(""))
    result = explainer.explain("Show sales", [], {})
    assert "Answer: No matching records were found" in result
    assert "Records: 0 records" in result

