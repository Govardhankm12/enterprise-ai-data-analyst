from app.ai.provider import LLMProvider


class ClarificationGenerator:

    def __init__(self, provider: LLMProvider):
        self.provider = provider

    def generate(self, question: str, schema: str) -> str:

        prompt = f"""
You are an AI assistant helping a business user query a database.

Your job is to explain what is ambiguous in the user's question
and ask the user for the missing information before generating SQL.

Database schema:
{schema}

User question:
{question}

The question has been detected as ambiguous.

Create a clear and helpful clarification message.

Your response should follow this structure:

1. Briefly explain that one detail is needed before the analysis can continue.

2. Explain the different possible interpretations of the user's question.
   If there are multiple meaningful choices, list them clearly as numbered options.

3. For each option, briefly explain what that option means in simple
   business language so that a non-technical user can understand the difference.

4. End with ONE clear question asking the user to choose or provide
   the missing information.

Important rules:
- Do NOT generate SQL.
- Do NOT execute or answer the original question.
- Do NOT make assumptions about what the user meant.
- Do NOT repeatedly ask the same clarification.
- Do NOT ask multiple unrelated questions.
- Keep the explanation concise but informative.
- Use the database schema to make the possible interpretations relevant.
- If the ambiguity is between metrics, explain what each metric represents.
- If the ambiguity is about filters, dates, categories, ranking, or grouping,
  explain the relevant choices.
- Make the response understandable to a normal business user.
- The final response must contain only the clarification message.
"""

        return self.provider.generate(prompt).strip()