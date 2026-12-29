from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.database import engine

from app.api.analyst import router as analyst_router
from app.api.upload import router as upload_router
from app.api.auth import router as auth_router
from app.api.admin import router as admin_router


app = FastAPI()


# Serve frontend files
app.mount(
    "/frontend",
    StaticFiles(directory="frontend"),
    name="frontend"
)


# API routers
app.include_router(upload_router, prefix="/api")
app.include_router(analyst_router, prefix="/analyst")
app.include_router(auth_router, prefix="/auth")
app.include_router(admin_router, prefix="/admin")


# Frontend home page
@app.get("/")
def home():
    return FileResponse("frontend/index.html")


# Database health check
@app.get("/health")
def health():
    try:
        with engine.connect():
            return {"database": "connected"}
    except Exception:
        return {"database": "disconnected"}