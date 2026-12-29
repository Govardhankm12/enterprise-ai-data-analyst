from app.ai.groq_provider import GroqProvider
from app.ai.ambiguity_detector import AmbiguityDetector
from app.db.schema_intelligence import get_database_schema


provider = GroqProvider()
detector = AmbiguityDetector(provider)

schema = get_database_schema()

questions = [
    "Show all employees in the AI Research department",
    "Show me sales"
]

for question in questions:

    result = detector.check(question, schema)

    print("\nQuestion:", question)
    print("Result:", result)