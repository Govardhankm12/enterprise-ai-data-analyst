
from app.ai.provider import LLMProvider


class SQLGenerator:

    def __init__(self, provider: LLMProvider):
        self.provider = provider

    def generate_sql(
        self,
        question: str,
        schema: str
    ) -> str:

        prompt = f"""
You are an expert PostgreSQL analytics query generator.

Convert the user's business question into one valid
PostgreSQL SELECT query using the supplied schema.

DATABASE SCHEMA:
{schema}

USER QUESTION:
{question}

QUERY DESIGN RULES:

1. Use only tables and columns present in the schema.
2. Generate exactly one read-only SELECT query.
3. Never generate INSERT, UPDATE, DELETE, DROP, ALTER,
   CREATE, TRUNCATE, GRANT, REVOKE, or other write operations.
4. Never use SELECT *. Select only relevant columns.
5. Use correct PostgreSQL syntax and valid aliases.
6. Never invent column names, tables, or metrics.
7. Use NULL-safe and appropriate aggregate calculations
   where necessary.
8. Do not add arbitrary filters or assumptions.

RESULT SHAPE RULES:

A. SINGLE VALUE QUESTIONS
For questions asking for one total, average, count,
minimum, or maximum, return one row containing the
requested aggregate with a meaningful column alias.

B. COMPARISON QUESTIONS
When comparing products, fruits, employees, departments,
or other categories, return:
- A category/name column.
- The relevant numeric measure.

Use GROUP BY and aggregate functions when needed.

C. RANKING QUESTIONS
For top-N or bottom-N requests:
- Return the entity being ranked.
- Return its numeric ranking measure.
- Order by that measure in the requested direction.
- Apply the requested limit.
- Use aggregation when ranking entities by totals.

D. ABOVE-AVERAGE QUESTIONS
Determine what is being compared and what "average"
refers to from the question and schema.

If comparing total quantities across products, calculate
each product's total quantity and compare it against
the average product-level total, rather than comparing
individual transaction rows against the average row.

Return the entity and its numeric measure so the result
can be visualized.

E. TIME-BASED QUESTIONS
When the user requests a trend over time, return a
date/time grouping and the corresponding numeric measure.

F. DETAIL/LIST QUESTIONS
For requests to list individual records, return the
requested descriptive columns. Do not invent an aggregate.

G. VISUALIZATION
Choose result columns that allow meaningful visualization
when the question requests a comparison, ranking,
distribution, or trend. Do not add unrelated columns
just to create a chart.

If the requested analysis genuinely cannot be expressed
using the available schema, do not invent data or columns.

OUTPUT RULES:
- Return SQL only.
- No explanations or commentary.
- No Markdown or code fences.
- No multiple SQL statements.
- Do not include a semicolon followed by another statement.
"""

        response = self.provider.generate(prompt)

        return self._clean_sql(response)

    @staticmethod
    def _clean_sql(sql: str) -> str:
        sql = sql.strip()

        # Remove Markdown code fences if the model adds them.
        if sql.startswith("```"):
            lines = sql.splitlines()

            if lines and lines[0].strip().startswith("```"):
                lines = lines[1:]

            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]

            sql = "\n".join(lines).strip()

        return sql
