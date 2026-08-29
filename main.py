from fastapi import FastAPI
from app.database import engine

app = FastAPI()


@app.get("/")
def home():
    return {"message": "Enterprise AI Data Analyst is running"}


@app.get("/health")
def health():
    try:
        with engine.connect():
            return {"database": "connected"}
    except Exception:
        return {"database": "disconnected"}