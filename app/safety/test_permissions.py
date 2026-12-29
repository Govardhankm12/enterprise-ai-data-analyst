from app.safety.permissions import check_sql_permissions


tests = [

    (
        "analyst",
        "SELECT name FROM employees"
    ),

    (
        "analyst",
        "SELECT name, salary FROM employees"
    ),

    (
        "manager",
        "SELECT name, salary FROM employees"
    ),

    (
        "analyst",
        "SELECT e.name FROM employees e"
    ),

    (
        "analyst",
        "SELECT e.name, e.salary FROM employees e"
    ),

    (
        "analyst",
        "SELECT * FROM projects"
    )
]


for role, sql in tests:

    allowed, message = check_sql_permissions(
        role,
        sql
    )

    print("\nRole:", role)
    print("SQL:", sql)
    print("Allowed:", allowed)
    print("Message:", message)