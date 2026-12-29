from fastapi import APIRouter, Depends, UploadFile, File
from fastapi.responses import JSONResponse
import pandas as pd
import re

from sqlalchemy import text

from app.core.security import get_current_user
from app.database import engine


router = APIRouter()


# ========================================
# PROTECTED TABLES
# ========================================

PROTECTED_TABLES = {
    "departments",
    "employees",
    "projects",
    "project_assignments",
    "audit_logs",
}


# ========================================
# SENSITIVE COLUMN NAMES
# ========================================

SENSITIVE_COLUMNS = {
    "password",
    "passwd",
    "ssn",
    "social_security_number",
    "credit_card",
    "credit_card_number",
    "card_number",
    "cvv",
    "pin",
    "secret",
    "api_key"
}


# ========================================
# CLEAN TABLE NAME
# ========================================

def clean_table_name(filename: str):

    table_name = filename.rsplit(".", 1)[0]

    table_name = table_name.lower()

    table_name = re.sub(
        r"[^a-z0-9_]",
        "_",
        table_name
    )

    table_name = re.sub(
        r"_+",
        "_",
        table_name
    )

    table_name = table_name.strip("_")


    if not table_name:
        table_name = "uploaded_data"


    if table_name[0].isdigit():
        table_name = "table_" + table_name


    return table_name


# ========================================
# CLEAN COLUMN NAMES
# ========================================

def clean_column_name(column):

    column = str(column).strip().lower()

    column = re.sub(
        r"[^a-z0-9_]",
        "_",
        column
    )

    column = re.sub(
        r"_+",
        "_",
        column
    )

    column = column.strip("_")


    if not column:
        column = "column"


    if column[0].isdigit():
        column = "column_" + column


    return column


# ========================================
# UPLOAD CSV
# ========================================

@router.post("/upload-csv")
async def upload_csv(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):

    # ========================================
    # CHECK FILE TYPE
    # ========================================

    if not file.filename:

        return {
            "success": False,
            "message": "No file selected"
        }


    if not file.filename.lower().endswith(".csv"):

        return {
            "success": False,
            "message": "Only CSV files are allowed"
        }


    # ========================================
    # CREATE SAFE TABLE NAME & CHECK PROTECTED TABLES
    # ========================================

    table_name = clean_table_name(
        file.filename
    )


    if table_name in PROTECTED_TABLES:

        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "message": (
                    f"Cannot overwrite protected table '{table_name}'"
                )
            }
        )


    # ========================================
    # READ FILE
    # ========================================

    contents = await file.read()


    if not contents:

        return {
            "success": False,
            "message": "Uploaded CSV file is empty"
        }


    file_path = "data/uploaded.csv"


    with open(
        file_path,
        "wb"
    ) as output_file:

        output_file.write(contents)


    # ========================================
    # READ CSV
    # ========================================

    try:

        dataframe = pd.read_csv(
            file_path
        )

    except Exception as error:

        return {
            "success": False,
            "message": f"Unable to read CSV file: {str(error)}"
        }


    # ========================================
    # VALIDATE DATA
    # ========================================

    if dataframe.empty:

        return {
            "success": False,
            "message": "CSV file contains no data"
        }


    if len(dataframe.columns) == 0:

        return {
            "success": False,
            "message": "CSV file contains no columns"
        }


    # ========================================
    # CLEAN COLUMN NAMES
    # ========================================

    original_columns = list(
        dataframe.columns
    )


    cleaned_columns = [
        clean_column_name(column)
        for column in original_columns
    ]


    # Make duplicate column names unique
    unique_columns = []

    used_columns = {}


    for column in cleaned_columns:

        if column not in used_columns:

            used_columns[column] = 0

            unique_columns.append(column)

        else:

            used_columns[column] += 1

            new_column = (
                f"{column}_{used_columns[column]}"
            )

            unique_columns.append(
                new_column
            )


    dataframe.columns = unique_columns


    # ========================================
    # CHECK SENSITIVE COLUMNS
    # ========================================

    sensitive_found = [
        column
        for column in dataframe.columns
        if column.lower() in SENSITIVE_COLUMNS
    ]


    if sensitive_found:

        return {
            "success": False,
            "message": (
                "CSV contains restricted sensitive columns: "
                + ", ".join(sensitive_found)
            )
        }


    # ========================================
    # IMPORT CSV INTO POSTGRESQL
    # ========================================

    dataframe.to_sql(
        table_name,
        engine,
        if_exists="replace",
        index=False
    )


    # ========================================
    # GRANT READ ACCESS
    # ========================================

    with engine.begin() as connection:

        connection.execute(
            text(
                f'GRANT SELECT ON TABLE "{table_name}" '
                f'TO analyst_readonly'
            )
        )


    # ========================================
    # RESPONSE
    # ========================================

    return {

        "success": True,

        "message":
            "CSV uploaded successfully",

        "table":
            table_name,

        "rows":
            len(dataframe),

        "columns":
            list(dataframe.columns)

    }