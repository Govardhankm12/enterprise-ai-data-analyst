const token =
    localStorage.getItem("access_token");

const username =
    localStorage.getItem("username");

const role =
    localStorage.getItem("role");


// ========================================
// AUTHENTICATION CHECK
// ========================================

if (!token) {

    window.location.href = "/";

}


// ========================================
// ADMIN ROLE CHECK
// ========================================

if (role !== "admin") {

    alert("Admin access required.");

    window.location.href =
        "/frontend/dashboard.html";

}


// ========================================
// DISPLAY ADMIN
// ========================================

document.getElementById(
    "adminInfo"
).textContent =
    `${username} (${role})`;


// ========================================
// LOGOUT
// ========================================

document.getElementById(
    "logoutButton"
).addEventListener(
    "click",
    function () {

        localStorage.removeItem(
            "access_token"
        );

        localStorage.removeItem(
            "username"
        );

        localStorage.removeItem(
            "role"
        );

        window.location.href = "/";

    }
);


// ========================================
// LOAD ADMIN DATA
// ========================================

loadMetrics();
loadHistory();


// ========================================
// LOAD METRICS
// ========================================

async function loadMetrics() {

    try {

        const response = await fetch(
            "/admin/metrics",
            {
                method: "GET",

                headers: {
                    "Authorization":
                        `Bearer ${token}`
                }
            }
        );


        if (response.status === 401) {

            logout();

            return;
        }


        const data =
            await response.json();


        if (!response.ok || data.success === false) {

            console.error(
                "Failed to load metrics:",
                data
            );

            return;
        }


        const metrics =
            data.metrics;


        document.getElementById(
            "totalQueries"
        ).textContent =
            metrics.total_queries;


        document.getElementById(
            "successfulQueries"
        ).textContent =
            metrics.successful_queries;


        document.getElementById(
            "unsafeQueries"
        ).textContent =
            metrics.unsafe_queries_blocked;


        document.getElementById(
            "permissionDenied"
        ).textContent =
            metrics.permission_denied;


        document.getElementById(
            "correctedQueries"
        ).textContent =
            metrics.corrected_queries;


    } catch (error) {

        console.error(
            "Metrics error:",
            error
        );

    }
}


// ========================================
// LOAD QUERY HISTORY
// ========================================

async function loadHistory() {

    const container =
        document.getElementById("history");


    try {

        const response = await fetch(
            "/admin/history",
            {
                method: "GET",

                headers: {
                    "Authorization":
                        `Bearer ${token}`
                }
            }
        );


        if (response.status === 401) {

            logout();

            return;
        }


        const data =
            await response.json();


        if (!response.ok || data.success === false) {

            container.textContent =
                data.message ||
                "Unable to load query history.";

            return;
        }


        displayHistory(
            data.history
        );


    } catch (error) {

        console.error(
            "History error:",
            error
        );

        container.textContent =
            "Unable to connect to the server.";

    }
}


// ========================================
// DISPLAY HISTORY TABLE
// ========================================

function displayHistory(history) {

    const container =
        document.getElementById("history");

    container.innerHTML = "";


    if (!history || history.length === 0) {

        container.textContent =
            "No query history available.";

        return;
    }


    const table =
        document.createElement("table");

    table.className =
        "history-table";


    // ========================================
    // TABLE HEADER
    // ========================================

    const headerRow =
        document.createElement("tr");


    const columns = [
        "User Role",
        "Question",
        "Generated SQL",
        "Safe",
        "Permission",
        "Corrected",
        "Status",
        "Created At"
    ];


    columns.forEach(
        function (column) {

            const th =
                document.createElement("th");

            th.textContent =
                column;

            headerRow.appendChild(th);

        }
    );


    table.appendChild(
        headerRow
    );


    // ========================================
    // TABLE DATA
    // ========================================

    history.forEach(
        function (item) {

            const row =
                document.createElement("tr");


            addCell(
                row,
                item.user_role
            );


            addCell(
                row,
                item.question
            );


            const sqlCell =
                addCell(
                    row,
                    item.generated_sql
                );

            sqlCell.className =
                "sql-cell";


            addCell(
                row,
                item.safe
                    ? "Yes"
                    : "No"
            );


            addCell(
                row,
                item.permission_granted
                    ? "Granted"
                    : "Denied"
            );


            addCell(
                row,
                item.corrected
                    ? "Yes"
                    : "No"
            );


            addCell(
                row,
                item.execution_status
            );


            addCell(
                row,
                formatDate(
                    item.created_at
                )
            );


            table.appendChild(row);

        }
    );


    container.appendChild(
        table
    );
}


// ========================================
// ADD TABLE CELL
// ========================================

function addCell(
    row,
    value
) {

    const cell =
        document.createElement("td");

    cell.textContent =
        value ?? "";

    row.appendChild(
        cell
    );

    return cell;
}


// ========================================
// FORMAT DATE
// ========================================

function formatDate(value) {

    if (!value) {
        return "";
    }

    const date =
        new Date(value);

    if (isNaN(date.getTime())) {
        return value;
    }

    return date.toLocaleString();
}


// ========================================
// LOGOUT HELPER
// ========================================

function logout() {

    localStorage.removeItem(
        "access_token"
    );

    localStorage.removeItem(
        "username"
    );

    localStorage.removeItem(
        "role"
    );

    window.location.href = "/";
}