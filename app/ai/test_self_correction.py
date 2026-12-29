from app.ai.groq_provider import GroqProvider
from app.ai.sql_corrector import SQLCorrector
from app.db.schema_intelligence import get_database_schema
from app.db.query_executor import execute_query


provider = GroqProvider()
corrector = SQLCorrector(provider)

schema = get_database_schema()

wrong_sql = "SELECT * FROM employee;"

print("Wrong SQL:")
print(wrong_sql)

try:
    execute_query(wrong_sql)

except Exception as error:

    print("\nDatabase Error:")
    print(error)

    corrected_sql = corrector.correct_sql(
        wrong_sql,
        str(error),
        schema
    )

    print("\nCorrected SQL:")
    print(corrected_sql)

    try:
        results = execute_query(corrected_sql)

        print("\nCorrected Query Results:")
        print(results)

    except Exception as retry_error:

        print("\nCorrection Failed:")
        print(retry_error)