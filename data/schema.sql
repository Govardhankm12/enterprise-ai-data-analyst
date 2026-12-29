CREATE TABLE departments (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL
);

CREATE TABLE employees (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(150) NOT NULL,
    salary NUMERIC(10,2),
    department_id INT REFERENCES departments(id)
);

CREATE TABLE projects (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    budget NUMERIC(12,2),
    department_id INT REFERENCES departments(id)
);

CREATE TABLE project_assignments (
    employee_id INT REFERENCES employees(id),
    project_id INT REFERENCES projects(id),
    role VARCHAR(100),
    PRIMARY KEY (employee_id, project_id)
);
CREATE TABLE audit_logs (
    id SERIAL PRIMARY KEY,
    user_role VARCHAR(50),
    question TEXT NOT NULL,
    generated_sql TEXT,
    safe BOOLEAN,
    permission_granted BOOLEAN,
    corrected BOOLEAN DEFAULT FALSE,
    execution_status VARCHAR(50),
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);