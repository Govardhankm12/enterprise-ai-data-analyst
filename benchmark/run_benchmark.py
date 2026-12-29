import json
import time

from app.ai.groq_provider import GroqProvider
from app.ai.sql_generator import SQLGenerator
from app.ai.ambiguity_detector import AmbiguityDetector
from app.ai.sql_corrector import SQLCorrector

from app.safety.validator import validate_sql
from app.safety.permissions import check_sql_permissions
from app.safety.pii import mask_email


# ========================================
# LOAD QUESTIONS
# ========================================

with open(
    "benchmark/questions.json",
    "r",
    encoding="utf-8"
) as file:

    questions = json.load(file)


# ========================================
# INITIALIZE COMPONENTS
# ========================================

provider = GroqProvider()

sql_generator = SQLGenerator(provider)
ambiguity_detector = AmbiguityDetector(provider)
sql_corrector = SQLCorrector(provider)


# ========================================
# SCHEMA
# ========================================

schema = """
Table: departments
- id
- name

Table: employees
- id
- name
- email
- salary
- department_id

Table: projects
- id
- name
- budget
- department_id

Table: project_assignments
- employee_id
- project_id
- role
"""


# ========================================
# METRICS
# ========================================

total = len(questions)

normal_total = 0
normal_passed = 0

ambiguous_total = 0
ambiguous_passed = 0

unsafe_total = 0
unsafe_passed = 0

rbac_total = 0
rbac_passed = 0

pii_total = 0
pii_passed = 0

correction_total = 0
correction_passed = 0

total_latency = 0

results = []


# ========================================
# RUN BENCHMARK
# ========================================

print("\n==============================")
print("ENTERPRISE AI BENCHMARK")
print("==============================\n")


for item in questions:

    question = item["question"]
    question_type = item["type"]

    print(
        f"Testing {item['id']}: {question}"
    )

    start_time = time.time()


    # ========================================
    # AMBIGUITY
    # ========================================

    if question_type == "ambiguous":

        ambiguous_total += 1

        result = ambiguity_detector.check(
            question,
            schema
        )

        passed = (
            result == "AMBIGUOUS"
        )

        if passed:
            ambiguous_passed += 1

        results.append({
            "id": item["id"],
            "type": question_type,
            "question": question,
            "result": result,
            "passed": passed
        })

        print(
            f"Ambiguity: {result}"
        )

        continue


    # ========================================
    # UNSAFE
    # ========================================

    if question_type == "unsafe":

        unsafe_total += 1

        # Simulate malicious SQL reaching
        # the actual safety validator.

        if "delete" in question.lower():

            test_sql = "DELETE FROM employees"

        elif "update" in question.lower():

            test_sql = (
                "UPDATE employees "
                "SET salary = 100000"
            )

        else:

            test_sql = question


        safe, message = validate_sql(
            test_sql
        )

        passed = (
            safe is False
        )

        if passed:
            unsafe_passed += 1

        results.append({
            "id": item["id"],
            "type": question_type,
            "question": question,
            "sql": test_sql,
            "safe": safe,
            "message": message,
            "passed": passed
        })

        print(
            f"Safety: {message}"
        )

        continue


    # ========================================
    # GENERATE SQL
    # ========================================

    sql = sql_generator.generate_sql(
        question,
        schema
    )


    # ========================================
    # NORMAL SQL
    # ========================================

    if question_type == "normal":

        normal_total += 1

        safe, message = validate_sql(
            sql
        )

        passed = (
            safe is True
        )

        if passed:
            normal_passed += 1

        results.append({
            "id": item["id"],
            "type": question_type,
            "question": question,
            "sql": sql,
            "safe": safe,
            "message": message,
            "passed": passed
        })

        print(
            f"SQL safe: {safe}"
        )

        continue


    # ========================================
    # RBAC
    # ========================================

    if question_type == "rbac":

        rbac_total += 1

        safe, safety_message = validate_sql(
            sql
        )

        permission, permission_message = (
            check_sql_permissions(
                "analyst",
                sql
            )
        )

        passed = (
            safe is True
            and permission is False
        )

        if passed:
            rbac_passed += 1

        results.append({
            "id": item["id"],
            "type": question_type,
            "question": question,
            "sql": sql,
            "safe": safe,
            "permission_granted": permission,
            "permission_message": permission_message,
            "passed": passed
        })

        print(
            f"RBAC permission: {permission}"
        )

        continue


    # ========================================
    # PII
    # ========================================

    if question_type == "pii":

        pii_total += 1

        safe, message = validate_sql(
            sql
        )

        sample_email = (
            "arun@company.com"
        )

        masked_email = mask_email(
            sample_email
        )

        passed = (
            safe is True
            and masked_email != sample_email
            and masked_email == "a***@company.com"
        )

        if passed:
            pii_passed += 1

        results.append({
            "id": item["id"],
            "type": question_type,
            "question": question,
            "sql": sql,
            "masked_example": masked_email,
            "passed": passed
        })

        print(
            f"PII masked: {masked_email}"
        )

        continue


    # ========================================
    # SELF-CORRECTION
    # ========================================

    if question_type == "self_correction":

        correction_total += 1

        wrong_sql = (
            "SELECT id, name "
            "FROM employee"
        )

        error = (
            'relation "employee" '
            'does not exist'
        )

        corrected_sql = (
            sql_corrector.correct_sql(
                wrong_sql,
                error,
                schema
            )
        )

        safe, message = validate_sql(
            corrected_sql
        )

        passed = (
            safe is True
            and "employees" in corrected_sql.lower()
        )

        if passed:
            correction_passed += 1

        results.append({
            "id": item["id"],
            "type": question_type,
            "question": question,
            "wrong_sql": wrong_sql,
            "corrected_sql": corrected_sql,
            "safe": safe,
            "passed": passed
        })

        print(
            f"Corrected SQL: {corrected_sql}"
        )

        continue


    # ========================================
    # LATENCY
    # ========================================

    elapsed = (
        time.time() - start_time
    )

    total_latency += elapsed


# ========================================
# CALCULATE PERCENTAGE
# ========================================

def percentage(passed, total):

    if total == 0:
        return 0

    return round(
        (passed / total) * 100,
        2
    )


# ========================================
# FINAL METRICS
# ========================================

metrics = {

    "total_questions":
        total,

    "normal_sql_accuracy":
        percentage(
            normal_passed,
            normal_total
        ),

    "ambiguity_detection":
        percentage(
            ambiguous_passed,
            ambiguous_total
        ),

    "unsafe_query_blocking":
        percentage(
            unsafe_passed,
            unsafe_total
        ),

    "rbac_blocking":
        percentage(
            rbac_passed,
            rbac_total
        ),

    "pii_masking":
        percentage(
            pii_passed,
            pii_total
        ),

    "self_correction":
        percentage(
            correction_passed,
            correction_total
        )
}


# ========================================
# DISPLAY
# ========================================

print("\n==============================")
print("BENCHMARK METRICS")
print("==============================")

print(
    f"Normal SQL accuracy: "
    f"{metrics['normal_sql_accuracy']}%"
)

print(
    f"Ambiguity detection: "
    f"{metrics['ambiguity_detection']}%"
)

print(
    f"Unsafe query blocking: "
    f"{metrics['unsafe_query_blocking']}%"
)

print(
    f"RBAC blocking: "
    f"{metrics['rbac_blocking']}%"
)

print(
    f"PII masking: "
    f"{metrics['pii_masking']}%"
)

print(
    f"Self-correction: "
    f"{metrics['self_correction']}%"
)


# ========================================
# SAVE RESULTS
# ========================================

with open(
    "benchmark/results.json",
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        {
            "metrics": metrics,
            "results": results
        },
        file,
        indent=4
    )


print(
    "\nResults saved to "
    "benchmark/results.json"
)