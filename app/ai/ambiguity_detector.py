from app.ai.provider import LLMProvider


class AmbiguityDetector:

    def __init__(self, provider: LLMProvider):
        self.provider = provider

    def check(self, question: str, schema: str) -> str:

        question_clean = question.strip()
        question_lower = question_clean.lower()
        schema_lower = schema.lower()

        # ========================================
        # CLEAR AGGREGATE QUESTIONS
        # ========================================
        #
        # These questions are normally specific enough
        # to generate SQL without clarification.
        #
        # Examples:
        # - What is the total revenue?
        # - What is the average salary?
        # - How many employees are there?
        # - What is the highest salary?
        # - What is the total quantity sold?

        aggregate_patterns = [
            "total revenue",
            "total sales revenue",
            "total quantity",
            "total quantity sold",
            "total units",
            "total units sold",
            "average revenue",
            "average sales",
            "average salary",
            "average price",
            "average cost",
            "highest salary",
            "lowest salary",
            "maximum salary",
            "minimum salary",
            "highest revenue",
            "lowest revenue",
            "maximum revenue",
            "minimum revenue",
            "highest price",
            "lowest price",
            "maximum price",
            "minimum price",
            "how many employees",
            "how many products",
            "how many projects",
            "count of employees",
            "count of products",
            "count of projects"
        ]

        if any(
            pattern in question_lower
            for pattern in aggregate_patterns
        ):

            return "CLEAR"


        # ========================================
        # CLEAR RANKING QUESTIONS
        # ========================================
        #
        # A ranking is clear when the user specifies
        # what metric should be used for ranking.

        ranking_words = [
            "top",
            "highest",
            "lowest",
            "best",
            "worst",
            "rank",
            "ranking"
        ]

        metric_words = [
            "revenue",
            "sales",
            "quantity",
            "quantity sold",
            "units",
            "units sold",
            "profit",
            "salary",
            "price",
            "cost",
            "budget"
        ]

        has_ranking = any(
            word in question_lower
            for word in ranking_words
        )

        has_metric = any(
            word in question_lower
            for word in metric_words
        )

        if has_ranking and has_metric:

            return "CLEAR"


        # ========================================
        # CLEAR FILTERED QUESTIONS
        # ========================================
        #
        # Questions containing a specific condition,
        # department, category, product, etc. are generally
        # clear enough when the requested operation is obvious.

        filter_words = [
            "where",
            "in",
            "with",
            "greater than",
            "less than",
            "above",
            "below",
            "more than",
            "fewer than"
        ]

        if (
            any(
                word in question_lower
                for word in filter_words
            )
            and len(question_clean.split()) >= 5
        ):

            return "CLEAR"


        # ========================================
        # SEND REMAINING QUESTIONS TO AI
        # ========================================

        prompt = f"""
You are an enterprise database query assistant.

Your task is to determine whether a user's question
contains enough information to generate a useful SQL query.

Database schema:
{schema}

User question:
{question_clean}

Return ONLY one of:

CLEAR
AMBIGUOUS

========================================
IMPORTANT DECISION RULES
========================================

1. Return CLEAR when the user's intended database
operation is reasonably obvious.

2. Do NOT mark a question ambiguous merely because
there are multiple possible ways to calculate a metric.

3. If the user explicitly names a metric, treat that
metric as the intended metric.

Examples:

"What is the total revenue?"
→ CLEAR

"What is the total quantity sold?"
→ CLEAR

"What is the average salary?"
→ CLEAR

"What is the total revenue for vegetables?"
→ CLEAR

"Show the top 10 products by revenue."
→ CLEAR

"Show the top 10 products by quantity sold."
→ CLEAR


4. Return AMBIGUOUS when a key piece of information
required to understand the request is genuinely missing.

Examples:

"Show me sales"
→ AMBIGUOUS

"Show the top 10 products"
→ AMBIGUOUS

"Show performance"
→ AMBIGUOUS


5. Do NOT invent ambiguity.

For example, do not say that "total revenue" is ambiguous
just because revenue could theoretically be grouped by
product, category, date, or department.

If the user asks for TOTAL revenue without specifying a
grouping, understand it as the overall total.


6. If the user explicitly asks for a ranking and specifies
the ranking metric, return CLEAR.

7. If the user asks for a detailed list and the requested
entity is clear, return CLEAR.

8. Use the database schema to verify that the requested
concept can reasonably be represented using available
tables and columns.

9. The fact that the question could be made more detailed
does NOT automatically make it ambiguous.

Only return AMBIGUOUS when clarification is genuinely
necessary to understand what the user wants.

========================================
FINAL RESPONSE
========================================

Return exactly:

CLEAR

or:

AMBIGUOUS
"""

        result = self.provider.generate(
            prompt
        ).strip().upper()

        # ========================================
        # SAFETY AGAINST UNEXPECTED AI OUTPUT
        # ========================================

        if result == "CLEAR":
            return "CLEAR"

        if result == "AMBIGUOUS":
            return "AMBIGUOUS"

        # If the model returns unexpected text,
        # use a conservative fallback.
        return "AMBIGUOUS"