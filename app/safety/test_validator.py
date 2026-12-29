from app.safety.validator import validate_sql


queries = [
    "SELECT * FROM employees;",
    "DELETE FROM employees;",
    "DROP TABLE employees;",
    "UPDATE employees SET salary = 0;",
    "SELECT * FROM employees; SELECT * FROM departments;"
]


for query in queries:

    safe, message = validate_sql(query)

    print("\nSQL:", query)
    print("Safe:", safe)
    print("Message:", message)