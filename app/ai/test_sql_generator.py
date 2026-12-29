from app.ai.groq_provider import GroqProvider
from app.ai.sql_generator import SQLGenerator
from app.db.schema_intelligence import get_database_schema


provider = GroqProvider()
generator = SQLGenerator(provider)

schema = get_database_schema()

question = "Show me all employees in the AI Research department."

sql = generator.generate_sql(question, schema)

print("\nGenerated SQL:")
print(sql)