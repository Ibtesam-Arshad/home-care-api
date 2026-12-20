from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_doctor, require_patient
from app.core.security import hash_password, normalize_pk_phone, verify_password
from app.models.models import DoctorProfile, SavedDoctor, User, UserRole
from app.routers.auth import serialize_doctor, serialize_patient
from app.schemas.auth import (
    DoctorProfileOut,
    DoctorProfileUpdate,
    PasswordUpdateRequest,
    PatientProfileOut,
    PatientProfileUpdate,
)

router = APIRouter(prefix="/me", tags=["Profile"])


@router.get("")
def get_my_profile(user: User = Depends(get_current_user)) -> dict[str, Any]:
    if user.role == UserRole.DOCTOR.value and user.doctor_profile is not None:
        return {
            "role": user.role,
            "doctor": serialize_doctor(user.doctor_profile).model_dump(),
        }
    if user.role == UserRole.PATIENT.value:
        return {
            "role": user.role,
            "patient": serialize_patient(user).model_dump(),
        }
    return {
        "role": user.role,
        "id": user.id,
        "name": user.full_name,
        "email": user.email,
    }


@router.patch("/patient", response_model=PatientProfileOut)
def update_patient_profile(
    payload: PatientProfileUpdate,
    user: User = Depends(require_patient),
    db: Session = Depends(get_db),
) -> PatientProfileOut:
    if payload.email is not None and payload.email != user.email:
        conflict = db.execute(
            select(User).where(User.email == payload.email, User.id != user.id)
        ).scalar_one_or_none()
        if conflict is not None:
            raise HTTPException(status_code=409, detail="Email is already in use.")
        user.email = payload.email

    if payload.phone is not None:
        try:
            normalized = normalize_pk_phone(payload.phone)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if normalized != user.phone:
            conflict = db.execute(
                select(User).where(User.phone == normalized, User.id != user.id)
            ).scalar_one_or_none()
            if conflict is not None:
                raise HTTPException(
                    status_code=409, detail="Phone number is already in use."
                )
            user.phone = normalized

    if payload.name is not None:
        user.full_name = payload.name.strip()
    if payload.city is not None:
        user.city = payload.city.strip()
    if payload.appointment_updates_enabled is not None:
        user.appointment_updates_enabled = payload.appointment_updates_enabled
    if payload.appointment_reminders_enabled is not None:
        user.appointment_reminders_enabled = payload.appointment_reminders_enabled
    if payload.news_enabled is not None:
        user.news_enabled = payload.news_enabled

    db.commit()
    db.refresh(user)
    return serialize_patient(user)


@router.patch("/doctor", response_model=DoctorProfileOut)
def update_doctor_profile(
    payload: DoctorProfileUpdate,
    profile: DoctorProfile = Depends(require_doctor),
    db: Session = Depends(get_db),
) -> DoctorProfileOut:
    user = profile.user

    if payload.email is not None and payload.email != user.email:
        conflict = db.execute(
            select(User).where(User.email == payload.email, User.id != user.id)
        ).scalar_one_or_none()
        if conflict is not None:
            raise HTTPException(status_code=409, detail="Email is already in use.")
        user.email = payload.email

    if payload.phone is not None:
        try:
            normalized = normalize_pk_phone(payload.phone)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if normalized != user.phone:
            conflict = db.execute(
                select(User).where(User.phone == normalized, User.id != user.id)
            ).scalar_one_or_none()
            if conflict is not None:
                raise HTTPException(
                    status_code=409, detail="Phone number is already in use."
                )
            user.phone = normalized

    if payload.name is not None:
        user.full_name = payload.name.strip()
    if payload.city is not None:
        user.city = payload.city.strip()
    if payload.specialty is not None:
        profile.specialty = payload.specialty.strip()
    if payload.title is not None:
        profile.title = payload.title.strip()
    if payload.qualification is not None:
        profile.qualification = payload.qualification.strip()
    if payload.experience_years is not None:
        profile.experience_years = payload.experience_years
    if payload.accepting_bookings is not None:
        profile.accepting_bookings = payload.accepting_bookings
    if payload.bank_name is not None:
        profile.bank_name = payload.bank_name.strip()
    if payload.account_title is not None:
        profile.account_title = payload.account_title.strip()
    if payload.iban is not None:
        profile.iban = payload.iban.strip().upper()
    if payload.booking_alerts_enabled is not None:
        profile.booking_alerts_enabled = payload.booking_alerts_enabled
    if payload.payout_alerts_enabled is not None:
        profile.payout_alerts_enabled = payload.payout_alerts_enabled
    if payload.email_summary_enabled is not None:
        profile.email_summary_enabled = payload.email_summary_enabled

    db.commit()
    db.refresh(profile)
    return serialize_doctor(profile)


@router.post("/password")
def set_or_change_password(
    payload: PasswordUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if user.password_hash is not None:
        if not payload.current_password or not verify_password(
            payload.current_password, user.password_hash
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect.",
            )

    user.password_hash = hash_password(payload.new_password)
    user.has_optional_password = True
    db.commit()
    return {"message": "Password updated successfully."}


@router.get("/saved-doctors")
def list_saved_doctors(
    user: User = Depends(require_patient),
    db: Session = Depends(get_db),
) -> dict[str, list[str]]:
    rows = db.execute(
        select(SavedDoctor.doctor_id).where(SavedDoctor.patient_id == user.id)
    ).scalars().all()
    return {"saved_doctor_ids": list(rows)}


@router.post("/saved-doctors/{doctor_id}/toggle")
def toggle_saved_doctor(
    doctor_id: str,
    user: User = Depends(require_patient),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doctor = db.get(DoctorProfile, doctor_id)
    if doctor is None:
        raise HTTPException(status_code=404, detail="Doctor not found.")

    existing = db.execute(
        select(SavedDoctor).where(
            SavedDoctor.patient_id == user.id,
            SavedDoctor.doctor_id == doctor_id,
        )
    ).scalar_one_or_none()

    if existing is not None:
        db.delete(existing)
        saved = False
    else:
        db.add(SavedDoctor(patient_id=user.id, doctor_id=doctor_id))
        saved = True

    db.commit()
    return {"doctor_id": doctor_id, "saved": saved}