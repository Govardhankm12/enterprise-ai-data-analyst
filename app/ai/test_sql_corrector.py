from app.ai.groq_provider import GroqProvider
from app.ai.sql_corrector import SQLCorrector
from app.db.schema_intelligence import get_database_schema


provider = GroqProvider()
corrector = SQLCorrector(provider)

schema = get_database_schema()

wrong_sql = "SELECT * FROM employee;"

error = 'relation "employee" does not exist'

corrected_sql = corrector.correct_sql(
    wrong_sql,
    error,
    schema
)

print("\nCorrected SQL:")
print(corrected_sql)