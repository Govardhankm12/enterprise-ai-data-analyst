from fastapi import APIRouter, Depends
from sqlalchemy import text

from app.database import engine
from app.core.security import get_current_user


router = APIRouter()


# ========================================
# ADMIN METRICS
# ========================================

@router.get("/metrics")
def get_admin_metrics(
    current_user: dict = Depends(get_current_user)
):

    # Only admin can access this endpoint
    if current_user["role"] != "admin":
        return {
            "success": False,
            "message": "Admin access required"
        }

    with engine.connect() as connection:

        total_queries = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM audit_logs
            """)
        ).scalar()

        successful_queries = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM audit_logs
                WHERE execution_status = 'success'
            """)
        ).scalar()

        unsafe_queries = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM audit_logs
                WHERE execution_status = 'unsafe'
            """)
        ).scalar()

        permission_denied = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM audit_logs
                WHERE execution_status = 'permission_denied'
            """)
        ).scalar()

        corrected_queries = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM audit_logs
                WHERE corrected = TRUE
            """)
        ).scalar()

    return {
        "success": True,
        "metrics": {
            "total_queries": total_queries,
            "successful_queries": successful_queries,
            "unsafe_queries_blocked": unsafe_queries,
            "permission_denied": permission_denied,
            "corrected_queries": corrected_queries
        }
    }


# ========================================
# QUERY HISTORY
# ========================================

@router.get("/history")
def get_query_history(
    current_user: dict = Depends(get_current_user)
):

    # Only admin can access query history
    if current_user["role"] != "admin":
        return {
            "success": False,
            "message": "Admin access required"
        }

    with engine.connect() as connection:

        result = connection.execute(
            text("""
                SELECT
                    id,
                    user_role,
                    question,
                    generated_sql,
                    safe,
                    permission_granted,
                    corrected,
                    execution_status,
                    error_message,
                    created_at
                FROM audit_logs
                ORDER BY created_at DESC
                LIMIT 20
            """)
        )

        history = [
            dict(row)
            for row in result.mappings().all()
        ]

    return {
        "success": True,
        "count": len(history),
        "history": history
    }