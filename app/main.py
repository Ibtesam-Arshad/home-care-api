from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.routers.appointments import router as appointments_router
from app.routers.auth import router as auth_router
from app.routers.doctors import clinics_router, doctors_router
from app.routers.payouts import admin_payouts_router, doctor_payouts_router
from app.routers.profile import media_router, router as profile_router
from app.routers.verification import (
    admin_verification_router,
    doctor_verification_router,
)

ADMIN_INDEX_PATH = Path(__file__).resolve().parent / "static" / "admin" / "index.html"

app = FastAPI(
    title=settings.app_name,
    version="0.6.0",
    description="Backend API for Home Care (Pakistan healthcare appointment platform).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(media_router)
app.include_router(doctor_verification_router)
app.include_router(admin_verification_router)
app.include_router(doctors_router)
app.include_router(clinics_router)
app.include_router(appointments_router)
app.include_router(doctor_payouts_router)
app.include_router(admin_payouts_router)


@app.get("/", tags=["System"])
def root() -> dict[str, str]:
    return {
        "service": settings.app_name,
        "status": "running",
        "docs": "/docs",
        "admin": "/admin",
    }


@app.get("/admin", include_in_schema=False)
def admin_panel() -> FileResponse:
    if not ADMIN_INDEX_PATH.exists():
        raise HTTPException(status_code=404, detail="Admin panel build not found.")
    return FileResponse(ADMIN_INDEX_PATH, media_type="text/html")


@app.get("/health", tags=["System"])
def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Database connection failed: {exc}",
        ) from exc

    return {
        "status": "ok",
        "environment": settings.app_env,
        "database": "connected",
    }