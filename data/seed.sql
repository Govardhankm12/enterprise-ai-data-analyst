INSERT INTO departments (name) VALUES
('Engineering'),
('AI Research'),
('Finance'),
('HR'),
('Marketing');

INSERT INTO employees (name, email, salary, department_id) VALUES
('Arun Kumar', 'arun@company.com', 85000, 1),
('Priya Sharma', 'priya@company.com', 92000, 2),
('Rahul Verma', 'rahul@company.com', 78000, 1),
('Sneha Rao', 'sneha@company.com', 70000, 4),
('Vikram Singh', 'vikram@company.com', 88000, 3),
('Ananya Das', 'ananya@company.com', 95000, 2),
('Kiran Patel', 'kiran@company.com', 72000, 5),
('Meera Nair', 'meera@company.com', 81000, 1);

INSERT INTO projects (name, budget, department_id) VALUES
('AI Assistant', 500000, 2),
('Data Platform', 350000, 1),
('Financial Analytics', 250000, 3),
('HR Automation', 180000, 4),
('Marketing Insights', 150000, 5);

INSERT INTO project_assignments (employee_id, project_id, role) VALUES
(2, 1, 'AI Engineer'),
(6, 1, 'ML Engineer'),
(1, 2, 'Backend Engineer'),
(3, 2, 'Software Engineer'),
(8, 2, 'Data Engineer'),
(5, 3, 'Financial Analyst'),
(4, 4, 'HR Specialist'),
(7, 5, 'Marketing Analyst');