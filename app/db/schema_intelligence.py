from sqlalchemy import inspect

from app.database import engine
from app.safety.permissions import get_allowed_tables


def get_database_schema(role=None):

    inspector = inspect(engine)

    if role:
        allowed_tables = get_allowed_tables(role)
    else:
        allowed_tables = {
            table: [
                column["name"]
                for column in inspector.get_columns(table)
            ]
            for table in inspector.get_table_names()
        }

    schema = []

    for table, columns in allowed_tables.items():

        schema.append(f"Table: {table}")

        for column in columns:
            column_info = inspector.get_columns(table)

            column_type = "unknown"

            for column_data in column_info:
                if column_data["name"] == column:
                    column_type = column_data["type"]
                    break

            schema.append(
                f"  - {column} ({column_type})"
            )

    return "\n".join(schema)