import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

load_dotenv()

DATABASE_URL = URL.create(
    "postgresql+psycopg2",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT"),
    database=os.getenv("DB_NAME")
)

engine = create_engine(DATABASE_URL)

print("Database connection configured")

ANALYST_DATABASE_URL = URL.create(
    "postgresql+psycopg2",
    username=os.getenv("ANALYST_DB_USER"),
    password=os.getenv("ANALYST_DB_PASSWORD"),
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT"),
    database=os.getenv("DB_NAME")
)

analyst_engine = create_engine(ANALYST_DATABASE_URL)