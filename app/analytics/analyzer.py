from statistics import mean
from decimal import Decimal


# ========================================
# CHECK NUMERIC VALUE
# ========================================

def is_numeric(value):

    return isinstance(
        value,
        (int, float, Decimal)
    )


# ========================================
# ANALYZE RESULTS
# ========================================

def analyze_results(results):

    # No results
    if not results:

        return {
            "row_count": 0,
            "numeric_columns": {},
            "summary": "No results found."
        }


    row_count = len(results)


    numeric_columns = {}


    # ========================================
    # FIND NUMERIC COLUMNS
    # ========================================

    for column in results[0].keys():

        values = []

        for row in results:

            value = row.get(column)

            if is_numeric(value):

                values.append(value)


        if values:

            numeric_columns[column] = values


    analysis = {

        "row_count": row_count,

        "numeric_columns": {}
    }


    # ========================================
    # CALCULATE STATISTICS
    # ========================================

    for column, values in numeric_columns.items():

        minimum = min(values)

        maximum = max(values)

        average = mean(values)


        # Find rows containing min/max
        minimum_rows = [
            row
            for row in results
            if row.get(column) == minimum
        ]


        maximum_rows = [
            row
            for row in results
            if row.get(column) == maximum
        ]


        analysis["numeric_columns"][column] = {

            "min": float(minimum),

            "max": float(maximum),

            "average": round(
                float(average),
                2
            ),

            "range": round(
                float(maximum - minimum),
                2
            ),

            "minimum_records": minimum_rows,

            "maximum_records": maximum_rows
        }


    # ========================================
    # SUMMARY
    # ========================================

    analysis["summary"] = (
        f"The query returned {row_count} records."
    )


    return analysis