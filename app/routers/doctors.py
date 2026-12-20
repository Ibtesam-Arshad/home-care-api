from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.database import get_db
from app.core.deps import require_doctor
from app.models.models import DoctorProfile, HospitalClinic, VerificationStatus
from app.schemas.doctors import (
    HospitalClinicCreate,
    HospitalClinicOut,
    HospitalClinicUpdate,
    PublicDoctorOut,
)

doctors_router = APIRouter(prefix="/doctors", tags=["Doctors & Search"])
clinics_router = APIRouter(
    prefix="/doctor/clinics",
    tags=["Doctor Schedule & Clinics"],
)


def _serialize_clinic(clinic: HospitalClinic) -> HospitalClinicOut:
    return HospitalClinicOut(
        id=clinic.id,
        doctor_id=clinic.doctor_id,
        name=clinic.name,
        address=clinic.address,
        city=clinic.city,
        fee_pkr=clinic.fee_pkr,
        days_label=clinic.days_label,
        hours_label=clinic.hours_label,
        slots_pkt=list(clinic.slots_pkt or []),
        closed_weekday=clinic.closed_weekday,
        is_active=clinic.is_active,
    )


def _serialize_public_doctor(
    profile: DoctorProfile,
    *,
    only_active_clinics: bool = True,
) -> PublicDoctorOut:
    clinics = [
        c
        for c in profile.clinics
        if (c.is_active if only_active_clinics else True)
    ]
    return PublicDoctorOut(
        id=profile.id,
        name=profile.user.full_name,
        pmdc_number=profile.pmdc_number,
        specialty=profile.specialty,
        title=profile.title,
        qualification=profile.qualification,
        experience_years=profile.experience_years,
        rating=profile.rating,
        review_count=profile.review_count,
        city=profile.user.city,
        base_fee_pkr=profile.base_fee_pkr,
        availability_label=profile.availability_label,
        photo_url=profile.user.photo_url,
        verification_status=profile.verification_status,
        accepting_bookings=profile.accepting_bookings,
        clinics=[_serialize_clinic(c) for c in clinics],
    )


def _recalculate_doctor_schedule_summary(
    db: Session,
    profile: DoctorProfile,
) -> None:
    clinics = db.execute(
        select(HospitalClinic)
        .where(HospitalClinic.doctor_id == profile.id)
        .order_by(HospitalClinic.created_at.asc())
    ).scalars().all()

    active_clinics = [c for c in clinics if c.is_active]

    if active_clinics:
        profile.base_fee_pkr = min(c.fee_pkr for c in active_clinics)
        first_slot = next(
            (c.slots_pkt[0] for c in active_clinics if c.slots_pkt),
            None,
        )
        profile.availability_label = (
            f"Today · {first_slot} PKT" if first_slot else "Schedule active"
        )
    elif clinics:
        profile.base_fee_pkr = min(c.fee_pkr for c in clinics)
        profile.availability_label = "No active slots"
    else:
        profile.availability_label = "No clinics configured"


# ---- Public Doctor Search Endpoints (PMDC-Approved Only) ----

@doctors_router.get("", response_model=list[PublicDoctorOut])
def search_doctors(
    q: str | None = Query(
        default=None,
        description="Search by doctor name, specialty, title, or hospital name",
    ),
    city: str | None = Query(default=None, examples=["Lahore"]),
    specialty: str | None = Query(default=None, examples=["Cardiology"]),
    hospital: str | None = Query(default=None, examples=["Hameed Latif"]),
    min_fee: int | None = Query(default=None, ge=0),
    max_fee: int | None = Query(default=None, ge=0),
    availability: str | None = Query(
        default=None,
        description="Filter by keyword such as 'today' or 'tomorrow'",
    ),
    accepting_only: bool = Query(default=True),
    sort_by: str = Query(
        default="rating",
        description="One of: rating, fee_low, fee_high, experience",
    ),
    db: Session = Depends(get_db),
) -> list[PublicDoctorOut]:
    stmt = (
        select(DoctorProfile)
        .options(
            joinedload(DoctorProfile.user),
            selectinload(DoctorProfile.clinics),
        )
        .where(DoctorProfile.verification_status == VerificationStatus.APPROVED.value)
    )
    if accepting_only:
        stmt = stmt.where(DoctorProfile.accepting_bookings.is_(True))

    profiles = db.execute(stmt).scalars().all()

    q_lower = q.strip().lower() if q else None
    city_lower = city.strip().lower() if city else None
    spec_lower = specialty.strip().lower() if specialty else None
    hosp_lower = hospital.strip().lower() if hospital else None
    avail_lower = availability.strip().lower() if availability else None

    filtered: list[DoctorProfile] = []
    for p in profiles:
        active_clinics = [c for c in p.clinics if c.is_active]

        if spec_lower and p.specialty.lower() != spec_lower:
            continue

        if city_lower:
            city_match = p.user.city.lower() == city_lower or any(
                c.city.lower() == city_lower for c in active_clinics
            )
            if not city_match:
                continue

        if hosp_lower:
            if not any(hosp_lower in c.name.lower() for c in active_clinics):
                continue

        if avail_lower and avail_lower not in p.availability_label.lower():
            continue

        fees = [c.fee_pkr for c in active_clinics] or [p.base_fee_pkr]
        if min_fee is not None and not any(f >= min_fee for f in fees):
            continue
        if max_fee is not None and not any(f <= max_fee for f in fees):
            continue

        if q_lower:
            haystack = " ".join(
                [
                    p.user.full_name,
                    p.specialty,
                    p.title,
                    p.qualification,
                    p.user.city,
                    *[f"{c.name} {c.address} {c.city}" for c in active_clinics],
                ]
            ).lower()
            if q_lower not in haystack:
                continue

        filtered.append(p)

    sort_key = sort_by.strip().lower()
    if sort_key == "fee_low":
        filtered.sort(key=lambda d: (d.base_fee_pkr, -d.rating))
    elif sort_key == "fee_high":
        filtered.sort(key=lambda d: (-d.base_fee_pkr, -d.rating))
    elif sort_key == "experience":
        filtered.sort(key=lambda d: (-d.experience_years, -d.rating))
    else:
        filtered.sort(key=lambda d: (-d.rating, -d.review_count))

    return [_serialize_public_doctor(p, only_active_clinics=True) for p in filtered]


@doctors_router.get("/{doctor_id}", response_model=PublicDoctorOut)
def get_public_doctor_detail(
    doctor_id: str,
    db: Session = Depends(get_db),
) -> PublicDoctorOut:
    profile = db.execute(
        select(DoctorProfile)
        .options(
            joinedload(DoctorProfile.user),
            selectinload(DoctorProfile.clinics),
        )
        .where(
            DoctorProfile.id == doctor_id,
            DoctorProfile.verification_status == VerificationStatus.APPROVED.value,
        )
    ).scalar_one_or_none()

    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="Verified doctor not found.",
        )

    return _serialize_public_doctor(profile, only_active_clinics=True)


# ---- Authenticated Doctor Schedule & Clinic CRUD Endpoints ----

@clinics_router.get("", response_model=list[HospitalClinicOut])
def list_my_clinics(
    profile: DoctorProfile = Depends(require_doctor),
    db: Session = Depends(get_db),
) -> list[HospitalClinicOut]:
    clinics = db.execute(
        select(HospitalClinic)
        .where(HospitalClinic.doctor_id == profile.id)
        .order_by(HospitalClinic.created_at.asc())
    ).scalars().all()
    return [_serialize_clinic(c) for c in clinics]


@clinics_router.post(
    "",
    response_model=HospitalClinicOut,
    status_code=status.HTTP_201_CREATED,
)
def add_my_clinic(
    payload: HospitalClinicCreate,
    profile: DoctorProfile = Depends(require_doctor),
    db: Session = Depends(get_db),
) -> HospitalClinicOut:
    clinic = HospitalClinic(
        doctor_id=profile.id,
        name=payload.name.strip(),
        address=payload.address.strip(),
        city=payload.city.strip(),
        fee_pkr=payload.fee_pkr,
        days_label=payload.days_label.strip(),
        hours_label=payload.hours_label.strip(),
        slots_pkt=payload.slots_pkt,
        closed_weekday=payload.closed_weekday,
        is_active=payload.is_active,
    )
    db.add(clinic)
    db.flush()

    _recalculate_doctor_schedule_summary(db, profile)
    db.commit()
    db.refresh(clinic)
    return _serialize_clinic(clinic)


@clinics_router.patch("/{clinic_id}", response_model=HospitalClinicOut)
def update_my_clinic(
    clinic_id: str,
    payload: HospitalClinicUpdate,
    profile: DoctorProfile = Depends(require_doctor),
    db: Session = Depends(get_db),
) -> HospitalClinicOut:
    clinic = db.execute(
        select(HospitalClinic).where(
            HospitalClinic.id == clinic_id,
            HospitalClinic.doctor_id == profile.id,
        )
    ).scalar_one_or_none()
    if clinic is None:
        raise HTTPException(status_code=404, detail="Clinic not found.")

    if payload.name is not None:
        clinic.name = payload.name.strip()
    if payload.address is not None:
        clinic.address = payload.address.strip()
    if payload.city is not None:
        clinic.city = payload.city.strip()
    if payload.fee_pkr is not None:
        clinic.fee_pkr = payload.fee_pkr
    if payload.days_label is not None:
        clinic.days_label = payload.days_label.strip()
    if payload.hours_label is not None:
        clinic.hours_label = payload.hours_label.strip()
    if payload.slots_pkt is not None:
        clinic.slots_pkt = payload.slots_pkt
    if payload.closed_weekday is not None:
        clinic.closed_weekday = payload.closed_weekday
    if payload.is_active is not None:
        clinic.is_active = payload.is_active

    db.flush()
    _recalculate_doctor_schedule_summary(db, profile)
    db.commit()
    db.refresh(clinic)
    return _serialize_clinic(clinic)


@clinics_router.post("/{clinic_id}/toggle", response_model=HospitalClinicOut)
def toggle_my_clinic_active(
    clinic_id: str,
    profile: DoctorProfile = Depends(require_doctor),
    db: Session = Depends(get_db),
) -> HospitalClinicOut:
    clinic = db.execute(
        select(HospitalClinic).where(
            HospitalClinic.id == clinic_id,
            HospitalClinic.doctor_id == profile.id,
        )
    ).scalar_one_or_none()
    if clinic is None:
        raise HTTPException(status_code=404, detail="Clinic not found.")

    clinic.is_active = not clinic.is_active
    db.flush()
    _recalculate_doctor_schedule_summary(db, profile)
    db.commit()
    db.refresh(clinic)
    return _serialize_clinic(clinic)


@clinics_router.delete("/{clinic_id}")
def delete_my_clinic(
    clinic_id: str,
    profile: DoctorProfile = Depends(require_doctor),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    clinic = db.execute(
        select(HospitalClinic).where(
            HospitalClinic.id == clinic_id,
            HospitalClinic.doctor_id == profile.id,
        )
    ).scalar_one_or_none()
    if clinic is None:
        raise HTTPException(status_code=404, detail="Clinic not found.")

    db.delete(clinic)
    db.flush()
    _recalculate_doctor_schedule_summary(db, profile)
    db.commit()
    return {"message": "Clinic removed from schedule.", "id": clinic_id}