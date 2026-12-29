from app.safety.pii import mask_email
from app.ai.ambiguity_detector import AmbiguityDetector
from app.analytics.analyzer import analyze_results


# ========================================
# PII TESTS
# ========================================

def test_email_is_masked():

    result = mask_email(
        "arun@company.com"
    )

    assert result == "a***@company.com"


def test_invalid_email_is_unchanged():

    result = mask_email(
        "invalid_email"
    )

    assert result == "invalid_email"


# ========================================
# ANALYZER TESTS
# ========================================

def test_result_analysis():

    results = [
        {
            "name": "Arun",
            "salary": 85000
        },
        {
            "name": "Priya",
            "salary": 92000
        },
        {
            "name": "Rahul",
            "salary": 78000
        }
    ]

    analysis = analyze_results(
        results
    )

    assert analysis["row_count"] == 3

    assert (
        analysis["numeric_columns"]["salary"]["min"]
        == 78000
    )

    assert (
        analysis["numeric_columns"]["salary"]["max"]
        == 92000
    )

    assert (
        analysis["numeric_columns"]["salary"]["average"]
        == 85000
    )


def test_empty_results():

    analysis = analyze_results([])

    assert analysis["row_count"] == 0


# ========================================
# AMBIGUITY DETECTOR TEST
# ========================================

def test_ambiguity_detector_returns_valid_result():

    class MockProvider:

        def generate(self, prompt):

            return "AMBIGUOUS"


    detector = AmbiguityDetector(
        MockProvider()
    )

    result = detector.check(
        "Show me sales",
        "Table: employees\n- name\n- salary"
    )

    assert result == "AMBIGUOUS"