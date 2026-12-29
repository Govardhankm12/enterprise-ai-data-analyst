from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.ai.ambiguity_detector import AmbiguityDetector
from app.ai.clarification import ClarificationGenerator
from app.ai.groq_provider import GroqProvider
from app.ai.sql_generator import SQLGenerator
from app.ai.sql_corrector import SQLCorrector

from app.db.schema_intelligence import get_database_schema
from app.db.query_executor import execute_query
from app.db.audit_logger import log_query

from app.safety.validator import validate_sql
from app.safety.permissions import check_sql_permissions
from app.safety.pii import mask_pii

from app.analytics.analyzer import analyze_results
from app.analytics.visualization import suggest_visualization
from app.analytics.explainer import ResultExplainer

from app.core.security import get_current_user


router = APIRouter()


# ========================================
# AI PROVIDER
# ========================================

provider = GroqProvider()


# ========================================
# AI COMPONENTS
# ========================================

generator = SQLGenerator(provider)
corrector = SQLCorrector(provider)
detector = AmbiguityDetector(provider)
clarifier = ClarificationGenerator(provider)
explainer = ResultExplainer(provider)


# ========================================
# REQUEST MODEL
# ========================================

class QuestionRequest(BaseModel):
    question: str
    clarification_answer: str | None = None


# ========================================
# ANALYST ENDPOINT
# ========================================

@router.post("/ask")
def ask_question(
    request: QuestionRequest,
    current_user: dict = Depends(get_current_user)
):

    # Get logged-in user's identity and role
    username = current_user["username"]
    current_role = current_user["role"]

    # Get role-aware database schema
    schema = get_database_schema(current_role)

    original_question = request.question.strip()
    clarification_answer = (
        request.clarification_answer.strip()
        if request.clarification_answer
        else None
    )

    # ========================================
    # STEP 1: HANDLE CLARIFICATION ANSWER
    # ========================================

    if clarification_answer:

        resolved_question = f"""
Original user question:
{original_question}

User's clarification:
{clarification_answer}

Resolve the original question using the user's clarification.
The clarification answer should be treated as additional context
for the original question.
"""

        question_for_analysis = resolved_question

    else:

        question_for_analysis = original_question

        # ========================================
        # STEP 2: CHECK FOR AMBIGUITY
        # ========================================

        ambiguity = detector.check(
            question_for_analysis,
            schema
        )

        if ambiguity == "AMBIGUOUS":

            clarification = clarifier.generate(
                question_for_analysis,
                schema
            )

            log_query(
                current_role,
                original_question,
                None,
                False,
                False,
                False,
                "clarification_required"
            )

            return {
                "question": original_question,
                "user": username,
                "role": current_role,
                "status": "clarification_required",
                "message": clarification
            }

    # ========================================
    # STEP 3: GENERATE SQL
    # ========================================

    sql = generator.generate_sql(
        question_for_analysis,
        schema
    )

    # ========================================
    # STEP 4: VALIDATE SQL SAFETY
    # ========================================

    safe, message = validate_sql(sql)

    if not safe:

        log_query(
            current_role,
            original_question,
            sql,
            False,
            False,
            False,
            "unsafe"
        )

        return {
            "question": original_question,
            "sql": sql,
            "safe": False,
            "message": message
        }

    # ========================================
    # STEP 5: CHECK RBAC PERMISSIONS
    # ========================================

    permission_allowed, permission_message = check_sql_permissions(
        current_role,
        sql
    )

    if not permission_allowed:

        log_query(
            current_role,
            original_question,
            sql,
            True,
            False,
            False,
            "permission_denied"
        )

        return {
            "question": original_question,
            "sql": sql,
            "safe": False,
            "permission_denied": True,
            "message": permission_message
        }

    # ========================================
    # STEP 6: EXECUTE SQL
    # ========================================

    try:

        results = execute_query(sql)

        # Mask PII before returning results
        results = [
            mask_pii(row, sql=sql)
            for row in results
        ]

        # Analyze results
        analysis = analyze_results(results)

        # Suggest visualization
        visualization = suggest_visualization(
            results,
            original_question
        )

        # Generate explanation
        explanation = explainer.explain(
            original_question,
            results,
            analysis
        )

        # Record successful query
        log_query(
            current_role,
            original_question,
            sql,
            True,
            True,
            False,
            "success"
        )

        return {
            "question": original_question,
            "user": username,
            "role": current_role,
            "sql": sql,
            "safe": True,
            "permission_denied": False,
            "message": "SQL is safe and permission is granted",
            "corrected": False,
            "results": results,
            "analysis": analysis,
            "visualization": visualization,
            "explanation": explanation
        }

    # ========================================
    # STEP 7: SQL EXECUTION FAILED
    # ========================================

    except Exception as error:

        corrected_sql = corrector.correct_sql(
            sql,
            str(error),
            schema
        )

        # ========================================
        # STEP 8: VALIDATE CORRECTED SQL
        # ========================================

        corrected_safe, corrected_message = validate_sql(
            corrected_sql
        )

        if not corrected_safe:

            log_query(
                current_role,
                original_question,
                corrected_sql,
                False,
                False,
                True,
                "corrected_sql_unsafe",
                corrected_message
            )

            return {
                "question": original_question,
                "sql": corrected_sql,
                "safe": False,
                "message": "Corrected SQL failed safety validation"
            }

        # ========================================
        # STEP 9: CHECK RBAC AGAIN
        # ========================================

        corrected_permission_allowed, corrected_permission_message = (
            check_sql_permissions(
                current_role,
                corrected_sql
            )
        )

        if not corrected_permission_allowed:

            log_query(
                current_role,
                original_question,
                corrected_sql,
                True,
                False,
                True,
                "corrected_sql_permission_denied",
                corrected_permission_message
            )

            return {
                "question": original_question,
                "sql": corrected_sql,
                "safe": False,
                "permission_denied": True,
                "message": corrected_permission_message
            }

        # ========================================
        # STEP 10: EXECUTE CORRECTED SQL
        # ========================================

        try:

            results = execute_query(corrected_sql)

            # Mask PII
            results = [
                mask_pii(row, sql=corrected_sql)
                for row in results
            ]

            # Analyze corrected results
            analysis = analyze_results(results)

            # Suggest visualization
            visualization = suggest_visualization(
                results,
                original_question
            )

            # Generate explanation
            explanation = explainer.explain(
                original_question,
                results,
                analysis
            )

            # Record corrected query
            log_query(
                current_role,
                original_question,
                corrected_sql,
                True,
                True,
                True,
                "success"
            )

            return {
                "question": original_question,
                "user": username,
                "role": current_role,
                "sql": corrected_sql,
                "safe": True,
                "permission_denied": False,
                "message": "SQL was automatically corrected and executed",
                "corrected": True,
                "results": results,
                "analysis": analysis,
                "visualization": visualization,
                "explanation": explanation
            }

        # ========================================
        # STEP 11: CORRECTION ALSO FAILED
        # ========================================

        except Exception as retry_error:

            log_query(
                current_role,
                original_question,
                corrected_sql,
                True,
                True,
                True,
                "execution_failed",
                str(retry_error)
            )

            return {
                "question": original_question,
                "sql": corrected_sql,
                "safe": True,
                "permission_denied": False,
                "message": "SQL execution failed after automatic correction",
                "error": str(retry_error),
                "corrected": True
            }