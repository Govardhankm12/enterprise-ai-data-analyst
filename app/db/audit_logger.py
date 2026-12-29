from app.database import engine
from sqlalchemy import text


def log_query(
    user_role,
    question,
    generated_sql,
    safe,
    permission_granted,
    corrected,
    execution_status,
    error_message=None
):

    query = text("""
        INSERT INTO audit_logs (
            user_role,
            question,
            generated_sql,
            safe,
            permission_granted,
            corrected,
            execution_status,
            error_message
        )
        VALUES (
            :user_role,
            :question,
            :generated_sql,
            :safe,
            :permission_granted,
            :corrected,
            :execution_status,
            :error_message
        )
    """)

    with engine.begin() as connection:

        connection.execute(
            query,
            {
                "user_role": user_role,
                "question": question,
                "generated_sql": generated_sql,
                "safe": safe,
                "permission_granted": permission_granted,
                "corrected": corrected,
                "execution_status": execution_status,
                "error_message": error_message
            }
        )