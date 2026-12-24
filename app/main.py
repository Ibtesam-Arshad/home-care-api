import logging
import secrets
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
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

logger = logging.getLogger("homecare.api")

ADMIN_INDEX_PATH = Path(__file__).resolve().parent / "static" / "admin" / "index.html"
MAX_JSON_REQUEST_BYTES = 1 * 1024 * 1024  # 1 MB
MAX_UPLOAD_REQUEST_BYTES = 7 * 1024 * 1024  # 7 MB (5 MB doc + multipart overhead)
UPLOAD_PATH_PREFIXES = ("/verification/documents", "/me/photo")
SENSITIVE_NO_STORE_PREFIXES = (
    "/auth",
    "/me",
    "/verification",
    "/appointments",
    "/doctor/",
    "/admin",
    settings.admin_panel_path,
)

app = FastAPI(
    title=settings.app_name,
    version="0.6.1",
    description="Backend API for Home Care (Pakistan healthcare appointment platform).",
    openapi_url=None if settings.is_production else "/openapi.json",
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.parsed_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


@app.middleware("http")
async def security_and_size_middleware(request: Request, call_next):
    # Early Content-Length guard to curb memory-exhaustion payloads.
    if request.method in {"POST", "PUT", "PATCH"}:
        raw_length = request.headers.get("content-length")
        if raw_length is not None:
            try:
                content_length = int(raw_length)
                if content_length < 0:
                    raise ValueError("negative")
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content={"detail": "Invalid Content-Length header."},
                )

            path = request.url.path
            is_upload = any(path.startswith(prefix) for prefix in UPLOAD_PATH_PREFIXES)
            limit = MAX_UPLOAD_REQUEST_BYTES if is_upload else MAX_JSON_REQUEST_BYTES
            if content_length > limit:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Request payload is too large."},
                )

    response = await call_next(request)

    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )
    if settings.is_production:
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains",
        )

    # Keep /media/avatars/* cacheable while disabling caching on sensitive routes.
    path = request.url.path
    if any(path.startswith(prefix) for prefix in SENSITIVE_NO_STORE_PREFIXES):
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("Pragma", "no-cache")

    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred."},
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
    if settings.is_production:
        return {
            "service": settings.app_name,
            "status": "running",
        }
    return {
        "service": settings.app_name,
        "status": "running",
        "docs": "/docs",
        "admin": settings.admin_panel_path,
    }


@app.get(settings.admin_panel_path, include_in_schema=False)
def admin_panel() -> HTMLResponse:
    if not ADMIN_INDEX_PATH.exists():
        raise HTTPException(status_code=404, detail="Admin panel build not found.")

    nonce = secrets.token_urlsafe(16)
    html = ADMIN_INDEX_PATH.read_text(encoding="utf-8").replace("{{CSP_NONCE}}", nonce)

    csp = (
        "default-src 'self'; "
        f"script-src 'nonce-{nonce}'; "
        f"style-src 'nonce-{nonce}'; "
        "img-src 'self' blob: data:; "
        "frame-src 'self' blob:; "
        "object-src 'self' blob:; "
        "connect-src 'self'; "
        "font-src 'self'; "
        "base-uri 'none'; "
        "form-action 'self'; "
        "frame-ancestors 'none'"
    )
    return HTMLResponse(
        content=html,
        headers={
            "Content-Security-Policy": csp,
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Pragma": "no-cache",
            "X-Robots-Tag": "noindex, nofollow",
        },
    )


@app.get("/health", tags=["System"])
def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Health check database failure")
        raise HTTPException(
            status_code=503,
            detail="Database unavailable.",
        )

    payload = {
        "status": "ok",
        "database": "connected",
    }
    if not settings.is_production:
        payload["environment"] = settings.app_env
    return payload