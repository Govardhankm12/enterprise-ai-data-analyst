from app.ai.groq_provider import GroqProvider
from app.ai.clarification import ClarificationGenerator
from app.db.schema_intelligence import get_database_schema


provider = GroqProvider()
clarifier = ClarificationGenerator(provider)

schema = get_database_schema()

question = "Show me sales"

clarification = clarifier.generate(
    question,
    schema
)

print("\nUser Question:")
print(question)

print("\nAI Clarification:")
print(clarification)