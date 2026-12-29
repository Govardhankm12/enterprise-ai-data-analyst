from sqlalchemy import text
from app.database import analyst_engine


def execute_query(sql: str):

    with analyst_engine.connect() as connection:
        result = connection.execute(text(sql))

        rows = result.mappings().all()

        return [dict(row) for row in rows]