# Home Care API

FastAPI + PostgreSQL backend for **Home Care**, a Pakistan-focused healthcare appointment platform supporting Patients, PMDC-verified Doctors, and Admin verification/payout workflows.

## Tech Stack
- **API:** FastAPI + Uvicorn (Python 3.12+)
- **Database:** PostgreSQL 16 (Docker Compose) + SQLAlchemy 2 + Alembic
- **Auth:** PyJWT (Bearer tokens), PBKDF2-SHA256 password hashing, DB-backed Patient OTP

## Local Quick Start (5 Commands)

1. **Copy environment variables:**
   ```powershell
   copy .env.example .env