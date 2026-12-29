from app.ai.provider import LLMProvider


class SQLCorrector:

    def __init__(self, provider: LLMProvider):
        self.provider = provider

    def correct_sql(
        self,
        sql: str,
        error: str,
        schema: str
    ) -> str:

        prompt = f"""
You are an expert PostgreSQL SQL debugger.

The following SQL failed during execution.

Database schema:
{schema}

Failed SQL:
{sql}

Database error:
{error}

Generate a corrected SQL query.

Rules:
- Generate only SQL.
- Only generate SELECT queries.
- Use only tables and columns present in the schema.
- Do not use SELECT *.
- Do not explain anything.
- Do not use Markdown.
- Do not wrap the SQL in ```sql or ``` code fences.
- Generate valid PostgreSQL SQL.
- Return only the corrected SQL query.
"""

        response = self.provider.generate(
            prompt
        ).strip()

        return self._clean_sql(response)

    # ========================================
    # CLEAN AI SQL OUTPUT
    # ========================================

    def _clean_sql(self, sql: str) -> str:

        sql = sql.strip()

        # Remove ```sql code fence
        if sql.startswith("```sql"):
            sql = sql[6:].strip()

        # Remove generic ``` code fence
        elif sql.startswith("```"):
            sql = sql[3:].strip()

        # Remove closing code fence
        if sql.endswith("```"):
            sql = sql[:-3].strip()

        return sql.strip()