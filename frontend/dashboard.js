const token = localStorage.getItem("access_token");
const username = localStorage.getItem("username");
const role = localStorage.getItem("role");

let resultChart = null;
let pendingQuestion = null;

const $ = (id) => document.getElementById(id);

// ========================================
// AUTHENTICATION
// ========================================

if (!token) {
    window.location.replace("/");
}

if ($("userName")) {
    $("userName").textContent = username || "User";
}

if ($("userRole")) {
    $("userRole").textContent = role || "Role";
}

$("logoutButton")?.addEventListener("click", logout);

function logout() {
    localStorage.removeItem("access_token");
    localStorage.removeItem("username");
    localStorage.removeItem("role");
    window.location.replace("/");
}

// ========================================
// CSV UPLOAD
// ========================================

$("uploadButton")?.addEventListener("click", uploadCSV);

async function uploadCSV() {
    const fileInput = $("csvFile");
    const message = $("uploadMessage");
    const button = $("uploadButton");

    if (!fileInput?.files?.length) {
        message.textContent = "Please select a CSV file.";
        return;
    }

    const file = fileInput.files[0];

    if (!file.name.toLowerCase().endsWith(".csv")) {
        message.textContent = "Only CSV files are allowed.";
        return;
    }

    const formData = new FormData();
    formData.append("file", file);

    button.disabled = true;
    message.textContent = "Uploading your CSV file...";

    try {
        const response = await fetch("/api/upload-csv", {
            method: "POST",
            headers: {
                Authorization: `Bearer ${token}`
            },
            body: formData
        });

        const data = await response.json();

        if (response.status === 401) {
            logout();
            return;
        }

        if (!response.ok || data.success === false) {
            message.textContent =
                data.message || "CSV upload failed.";
            return;
        }

        message.textContent =
            `Upload successful! Table "${data.table}" created with ${data.rows} rows.`;

    } catch (error) {
        console.error("CSV upload error:", error);
        message.textContent = "Unable to connect to the server.";
    } finally {
        button.disabled = false;
    }
}

// ========================================
// ANALYZE QUESTION
// ========================================

$("analyzeButton")?.addEventListener("click", () => {
    const question = $("question")?.value.trim();

    if (!question) {
        $("analysisStatus").textContent =
            "Please enter a question.";
        $("question").focus();
        return;
    }

    pendingQuestion = question;
    analyzeQuestion(question);
});

async function analyzeQuestion(question, clarificationAnswer = "") {
    const button = $("analyzeButton");
    const status = $("analysisStatus");

    button.disabled = true;

    status.textContent = clarificationAnswer
        ? "Using your clarification and analyzing the data..."
        : "Analyzing your data...";

    removeClarificationUI();

    try {
        const response = await fetch("/analyst/ask", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                Authorization: `Bearer ${token}`
            },
            body: JSON.stringify({
                question: question,
                clarification_answer: clarificationAnswer || null
            })
        });

        const data = await response.json();

        if (response.status === 401) {
            logout();
            return;
        }

        if (!response.ok) {
            status.textContent =
                data.detail || data.message || "Analysis failed.";

            clearResults();
            return;
        }

        if (data.status === "clarification_required") {
            clearResults();

            status.textContent =
                "Please clarify your question below.";

            displayClarification(data.message);
            return;
        }

        if (data.safe === false || data.permission_denied === true) {
            status.textContent =
                data.message || "The request was blocked.";

            $("sql").textContent = cleanSQL(data.sql || "");

            $("explanation").textContent =
                data.message || "The analysis could not be completed.";

            $("visualization").textContent =
                "Visualization unavailable for this request.";

            $("results").textContent = "No results available.";

            clearChart();
            return;
        }

        status.textContent = data.corrected
            ? "Analysis completed after automatic SQL correction."
            : "Analysis completed successfully.";

        $("sql").textContent = cleanSQL(data.sql || "");

        displayExplanation(data.explanation);
        displayVisualization(data.visualization, data.results);
        displayResults(data.results);
        displayChart(data.visualization, data.results);

    } catch (error) {
        console.error("Analysis error:", error);

        status.textContent =
            "Unable to connect to the server. Check that FastAPI is running.";

        clearResults();

    } finally {
        button.disabled = false;
    }
}

// ========================================
// CLARIFICATION UI
// ========================================

function displayClarification(message) {
    removeClarificationUI();

    const box = document.createElement("section");
    box.id = "clarificationBox";
    box.className = "clarification-box";

    const heading = document.createElement("h3");
    heading.textContent = "Let's clarify your request";

    const description = document.createElement("div");
    description.className = "clarification-text";
    description.textContent =
        message || "Please provide more details about your question.";

    const label = document.createElement("label");
    label.className = "clarification-label";
    label.htmlFor = "clarificationAnswer";
    label.textContent = "Your answer";

    const input = document.createElement("input");
    input.id = "clarificationAnswer";
    input.className = "clarification-input";
    input.type = "text";
    input.placeholder = "Example: Rank by total quantity sold";

    const button = document.createElement("button");
    button.id = "clarificationButton";
    button.className = "primary-button";
    button.type = "button";
    button.textContent = "Continue Analysis";

    box.append(heading, description, label, input, button);

    $("analyzeButton").parentElement.insertAdjacentElement(
        "afterend",
        box
    );

    $("analyzeButton").disabled = true;

    async function continueAnalysis() {
        const answer = input.value.trim();

        if (!answer) {
            $("analysisStatus").textContent =
                "Please enter your answer first.";

            input.focus();
            return;
        }

        if (!pendingQuestion) {
            $("analysisStatus").textContent =
                "Please submit your question again.";
            return;
        }

        button.disabled = true;
        input.disabled = true;

        await analyzeQuestion(pendingQuestion, answer);
    }

    button.addEventListener("click", continueAnalysis);

    input.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
            event.preventDefault();
            continueAnalysis();
        }
    });

    input.focus();
}

function removeClarificationUI() {
    $("clarificationBox")?.remove();

    if ($("analyzeButton")) {
        $("analyzeButton").disabled = false;
    }
}

// ========================================
// EXPLANATION DISPLAY
// ========================================

function displayExplanation(explanation) {
    const container = $("explanation");
    container.replaceChildren();

    if (!explanation || !String(explanation).trim()) {
        container.textContent = "No explanation available.";
        return;
    }

    const text = String(explanation)
        .replace(/\r\n?/g, "\n")
        .replace(/\*{1,3}/g, "")
        .replace(/`+/g, "")
        .replace(/\u00a0|\u202f/g, " ")
        .replace(/\\([*-])/g, "$1")
        .trim();

    const pattern =
        /\b(Answer|Records|Key\s+Findings|Takeaway)\s*:\s*/gi;

    const matches = [...text.matchAll(pattern)];
    const sections = new Map();

    for (let i = 0; i < matches.length; i++) {
        const match = matches[i];
        const start = match.index + match[0].length;

        const end = i + 1 < matches.length
            ? matches[i + 1].index
            : text.length;

        const key = match[1]
            .replace(/\s+/g, " ")
            .toLowerCase();

        const value = cleanExplanationText(
            text.slice(start, end)
        );

        if (!value) continue;

        sections.set(
            key,
            sections.has(key)
                ? mergeUniqueSentences(sections.get(key), value)
                : value
        );
    }

    const order = [
        ["answer", "Answer"],
        ["records", "Records"],
        ["key findings", "Key Findings"],
        ["takeaway", "Takeaway"]
    ];

    let rendered = 0;

    for (const [key, title] of order) {
        const value = sections.get(key);
        if (!value) continue;

        const section = document.createElement("section");
        section.className = "explanation-section";

        if (key === "answer") {
            section.classList.add("answer-section");
        } else if (key === "takeaway") {
            section.classList.add("takeaway-section");
        } else if (key === "key findings") {
            section.classList.add("key-findings-section");
        } else if (key === "records") {
            section.classList.add("records-section");
        }

        const heading = document.createElement("h4");
        heading.textContent = title;

        const paragraph = document.createElement("p");
        paragraph.textContent = value;

        section.append(heading, paragraph);
        container.appendChild(section);
        rendered++;
    }

    if (!rendered) {
        const paragraph = document.createElement("p");
        paragraph.textContent = cleanExplanationText(text);
        container.appendChild(paragraph);
    }
}

function mergeUniqueSentences(existing, incoming) {
    const seen = new Set();
    const output = [];

    for (const sentence of [
        ...splitSentences(existing),
        ...splitSentences(incoming)
    ]) {
        const normalized = normalizeForComparison(sentence);

        if (!normalized || seen.has(normalized)) continue;

        seen.add(normalized);
        output.push(sentence.trim());
    }

    return output.join(" ");
}

function splitSentences(text) {
    return String(text || "")
        .split(/(?<=[.!?])\s+/)
        .map(sentence => sentence.trim())
        .filter(Boolean);
}

function cleanExplanationText(text) {
    return String(text || "")
        .replace(/\*{1,3}/g, "")
        .replace(/`+/g, "")
        .replace(/\\([*-])/g, "$1")
        .replace(/\u00a0|\u202f/g, " ")
        .replace(/\s+/g, " ")
        .replace(/^[\s•*-]+|[\s•*-]+$/g, "")
        .trim();
}

function normalizeForComparison(text) {
    return cleanExplanationText(text)
        .toLowerCase()
        .replace(/[^\p{L}\p{N}\s.]/gu, "")
        .replace(/\s+/g, " ")
        .trim();
}

// ========================================
// RESULTS TABLE
// ========================================

function displayResults(results) {
    const container = $("results");
    container.replaceChildren();

    if (!Array.isArray(results) || results.length === 0) {
        container.textContent = "No results found.";
        return;
    }

    const table = document.createElement("table");
    const thead = document.createElement("thead");
    const headerRow = document.createElement("tr");
    const columns = Object.keys(results[0]);

    for (const column of columns) {
        const th = document.createElement("th");
        th.textContent = formatColumnName(column);
        headerRow.appendChild(th);
    }

    thead.appendChild(headerRow);

    const tbody = document.createElement("tbody");

    for (const row of results) {
        const tr = document.createElement("tr");

        for (const column of columns) {
            const td = document.createElement("td");
            td.textContent = formatCellValue(row[column]);
            tr.appendChild(td);
        }

        tbody.appendChild(tr);
    }

    table.append(thead, tbody);
    container.appendChild(table);
}

function formatCellValue(value) {
    if (value === null || value === undefined) {
        return "—";
    }

    if (typeof value === "number") {
        return formatNumber(value);
    }

    if (
        typeof value === "string" &&
        value.trim() !== "" &&
        Number.isFinite(Number(value))
    ) {
        return formatNumber(value);
    }

    return String(value);
}

function formatNumber(value) {
    if (value === null || value === undefined || value === "") {
        return "—";
    }

    const number = Number(value);

    if (!Number.isFinite(number)) {
        return String(value);
    }

    return new Intl.NumberFormat("en-IN", {
        maximumFractionDigits: 2,
        minimumFractionDigits: 0
    }).format(number);
}

function formatColumnName(column) {
    return String(column || "")
        .replace(/_/g, " ")
        .replace(/\b\w/g, character => character.toUpperCase());
}

// ========================================
// VISUALIZATION INFORMATION
// ========================================

function displayVisualization(visualization, results = []) {
    const container = $("visualization");
    container.replaceChildren();

    if (!visualization) {
        container.textContent = "No visualization recommendation.";
        return;
    }

    if (visualization.chart_type === "metric") {
        const card = document.createElement("div");
        card.className = "metric-card";

        const label = document.createElement("div");
        label.className = "metric-label";

        label.textContent = formatColumnName(
            visualization.value_column ||
            (results[0] ? Object.keys(results[0])[0] : "Result")
        );

        const value = document.createElement("div");
        value.className = "metric-value";

        const metricValue = visualization.value !== undefined
            ? visualization.value
            : results[0]
                ? results[0][Object.keys(results[0])[0]]
                : null;

        value.textContent = formatNumber(metricValue);

        const reason = document.createElement("div");
        reason.className = "metric-reason";

        reason.textContent =
            visualization.reason || "Single aggregate result";

        card.append(label, value, reason);
        container.appendChild(card);
        return;
    }

    const chartTypeLabel = visualization.is_ranking
        ? "Horizontal Ranking Bar"
        : (visualization.chart_type || "table");

    addVisualizationLine(
        container,
        "Chart Type",
        chartTypeLabel
    );

    if (visualization.x_axis) {
        addVisualizationLine(
            container,
            "X Axis",
            formatColumnName(visualization.x_axis)
        );
    }

    if (visualization.y_axis) {
        addVisualizationLine(
            container,
            "Y Axis",
            formatColumnName(visualization.y_axis)
        );
    }

    if (visualization.reason) {
        const reason = document.createElement("p");
        reason.textContent = visualization.reason;
        container.appendChild(reason);
    }
}

function addVisualizationLine(container, label, value) {
    const paragraph = document.createElement("p");
    const strong = document.createElement("strong");

    strong.textContent = `${label}: `;

    paragraph.append(
        strong,
        document.createTextNode(String(value))
    );

    container.appendChild(paragraph);
}

// ========================================
// CHART RENDERING
// ========================================

function displayChart(visualization, results) {
    clearChart();

    const chartContainer = document.querySelector(".chart-container");

    if (!chartContainer) return;

    if (
        !visualization ||
        !Array.isArray(results) ||
        results.length === 0
    ) {
        return;
    }

    const chartType = visualization.chart_type;

    if (chartType === "table" || chartType === "metric") {
        return;
    }

    const supportedTypes = ["bar", "line", "pie", "doughnut"];

    if (!supportedTypes.includes(chartType)) {
        return;
    }

    const xAxis = visualization.x_axis;
    const yAxis = visualization.y_axis;

    if (!xAxis || !yAxis) return;

    // Filter out rows where the metric value is null, undefined, or non-numeric
    let chartRows = results.filter(row => {
        if (!row) return false;
        const val = row[yAxis];
        return val !== null && val !== undefined && val !== "" && Number.isFinite(Number(val));
    });

    if (chartRows.length === 0) return;

    // Preserve result ordering from SQL query.
    // If visualization explicitly flags ranking and rows are not ordered, sort in the question's direction.
    if (visualization.is_ranking) {
        const isAscendingRanking =
            pendingQuestion &&
            /\b(lowest|bottom|worst|least|minimum|cheapest)\b/i.test(pendingQuestion);

        let isOrdered = true;
        for (let i = 1; i < chartRows.length; i++) {
            const prev = Number(chartRows[i - 1][yAxis]);
            const curr = Number(chartRows[i][yAxis]);
            if (isAscendingRanking ? curr < prev : curr > prev) {
                isOrdered = false;
                break;
            }
        }

        if (!isOrdered) {
            chartRows.sort((a, b) => {
                const valA = Number(a[yAxis]);
                const valB = Number(b[yAxis]);
                return isAscendingRanking ? valA - valB : valB - valA;
            });
        }
    }

    // Handle large result sets safely: display top 20 in chart, full set in table
    const MAX_CHART_ITEMS = 20;
    const isTruncated = chartRows.length > MAX_CHART_ITEMS;
    const displayRows = isTruncated ? chartRows.slice(0, MAX_CHART_ITEMS) : chartRows;

    let captionEl = chartContainer.querySelector(".chart-caption");
    if (isTruncated) {
        if (!captionEl) {
            captionEl = document.createElement("div");
            captionEl.className = "chart-caption";
            chartContainer.appendChild(captionEl);
        }
        captionEl.textContent = `Showing first ${MAX_CHART_ITEMS} of ${chartRows.length} records. Full data in table below.`;
    } else if (captionEl) {
        captionEl.remove();
    }

    const isRankingBar =
        chartType === "bar" && (visualization.is_ranking || displayRows.length >= 5);

    const labels = displayRows.map(row => {
        const val = row[xAxis];
        if (val === null || val === undefined || val === "") return "—";
        return String(val);
    });

    const values = displayRows.map(row => Number(row[yAxis]));

    const canvas = $("resultChart");

    if (!canvas || typeof Chart === "undefined") {
        console.error("Chart.js is unavailable.");
        return;
    }

    const isPie =
        chartType === "pie" || chartType === "doughnut";

    chartContainer.classList.add("chart-visible");

    chartContainer.style.height = isRankingBar
        ? `${Math.min(650, Math.max(280, displayRows.length * 36))}px`
        : window.innerWidth <= 700
            ? "310px"
            : "360px";

    const primaryColor = "#2563eb";
    const primaryHover = "#1d4ed8";
    const palette = [
        "#2563eb", "#0d9488", "#f59e0b", "#8b5cf6",
        "#ec4899", "#06b6d4", "#10b981", "#f97316",
        "#6366f1", "#64748b"
    ];

    let datasetConfig = {
        label: formatColumnName(yAxis),
        data: values
    };

    if (isPie) {
        datasetConfig.backgroundColor = palette.slice(0, displayRows.length);
        datasetConfig.borderColor = "#ffffff";
        datasetConfig.borderWidth = 2;
        datasetConfig.hoverOffset = 6;
    } else if (chartType === "line") {
        datasetConfig.borderColor = primaryColor;
        datasetConfig.backgroundColor = "rgba(37, 99, 235, 0.08)";
        datasetConfig.fill = true;
        datasetConfig.tension = 0.3;
        datasetConfig.borderWidth = 2.5;
        datasetConfig.pointRadius = 4;
        datasetConfig.pointHoverRadius = 6;
        datasetConfig.pointBackgroundColor = primaryColor;
        datasetConfig.pointBorderColor = "#ffffff";
        datasetConfig.pointBorderWidth = 2;
    } else {
        datasetConfig.backgroundColor = "rgba(37, 99, 235, 0.85)";
        datasetConfig.hoverBackgroundColor = primaryHover;
        datasetConfig.borderColor = primaryColor;
        datasetConfig.borderWidth = 1.5;
        datasetConfig.borderRadius = isRankingBar
            ? { topRight: 4, bottomRight: 4 }
            : { topLeft: 4, topRight: 4 };
    }

    const options = {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 350 },

        plugins: {
            legend: {
                display: isPie,
                position: "bottom",
                labels: {
                    color: "#334155",
                    font: { size: 12 },
                    padding: 16,
                    usePointStyle: true
                }
            },

            tooltip: {
                backgroundColor: "#1e293b",
                titleColor: "#f8fafc",
                bodyColor: "#f8fafc",
                borderColor: "#334155",
                borderWidth: 1,
                padding: 10,
                boxPadding: 4,
                usePointStyle: true,
                callbacks: {
                    title(contexts) {
                        if (!contexts.length) return "";
                        return contexts[0].label || "";
                    },
                    label(context) {
                        const raw = context.raw;
                        const num = Number(raw);
                        const displayVal = Number.isFinite(num) ? formatNumber(num) : (raw ?? "—");
                        return ` ${formatColumnName(yAxis)}: ${displayVal}`;
                    }
                }
            }
        }
    };

    if (!isPie) {
        if (isRankingBar) {
            options.indexAxis = "y";

            options.scales = {
                x: {
                    beginAtZero: true,
                    grid: {
                        color: "#f1f5f9",
                        drawBorder: false
                    },
                    ticks: {
                        color: "#64748b",
                        font: { size: 12 },
                        callback(value) {
                            return formatNumber(value);
                        }
                    }
                },

                y: {
                    grid: {
                        display: false
                    },
                    ticks: {
                        color: "#334155",
                        font: { size: 12 },
                        autoSkip: false
                    }
                }
            };
        } else {
            options.scales = {
                x: {
                    grid: {
                        display: false
                    },
                    ticks: {
                        color: "#334155",
                        font: { size: 12 },
                        maxRotation: 35,
                        minRotation: 0,
                        autoSkip: true
                    }
                },

                y: {
                    beginAtZero: true,
                    grid: {
                        color: "#f1f5f9",
                        drawBorder: false
                    },
                    ticks: {
                        color: "#64748b",
                        font: { size: 12 },
                        callback(value) {
                            return formatNumber(value);
                        }
                    }
                }
            };
        }
    }

    resultChart = new Chart(canvas, {
        type: chartType,
        data: {
            labels,
            datasets: [datasetConfig]
        },
        options
    });
}

function clearChart() {
    if (resultChart) {
        resultChart.destroy();
        resultChart = null;
    }

    const chartContainer = document.querySelector(".chart-container");

    if (chartContainer) {
        chartContainer.classList.remove("chart-visible");
        chartContainer.style.height = "";
        const captionEl = chartContainer.querySelector(".chart-caption");
        if (captionEl) captionEl.remove();
    }
}

// ========================================
// CLEAR RESULTS
// ========================================

function clearResults() {
    $("results").textContent = "No results available.";
    $("explanation").textContent = "No explanation available.";
    $("visualization").textContent = "No visualization available.";
    $("sql").textContent = "No SQL generated.";

    clearChart();
}

// ========================================
// SQL DISPLAY
// ========================================

function cleanSQL(sql) {
    return String(sql)
        .trim()
        .replace(/^```(?:sql)?\s*/i, "")
        .replace(/\s*```$/, "")
        .trim() || "No SQL generated.";
}
