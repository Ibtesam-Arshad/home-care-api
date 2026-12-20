import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    hash_password,
    mask_bank_account,
    normalize_pk_phone,
    verify_password,
)
from app.models.models import (
    DoctorProfile,
    OtpCode,
    User,
    UserRole,
    VerificationStatus,
)
from app.schemas.auth import (
    AdminAuthResponse,
    DoctorAuthResponse,
    DoctorProfileOut,
    DoctorRegisterRequest,
    EmailPasswordLoginRequest,
    PatientAuthResponse,
    PatientOtpRequest,
    PatientOtpRequestResponse,
    PatientOtpVerifyRequest,
    PatientPasswordLoginRequest,
    PatientProfileOut,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def serialize_patient(user: User) -> PatientProfileOut:
    return PatientProfileOut(
        id=user.id,
        role=user.role,
        name=user.full_name,
        email=user.email,
        phone=user.phone,
        city=user.city,
        photo_url=user.photo_url,
        has_optional_password=user.has_optional_password,
        appointment_updates_enabled=user.appointment_updates_enabled,
        appointment_reminders_enabled=user.appointment_reminders_enabled,
        news_enabled=user.news_enabled,
    )


def serialize_doctor(profile: DoctorProfile) -> DoctorProfileOut:
    user = profile.user
    return DoctorProfileOut(
        id=profile.id,
        user_id=user.id,
        role=user.role,
        name=user.full_name,
        email=user.email,
        phone=user.phone,
        city=user.city,
        photo_url=user.photo_url,
        pmdc_number=profile.pmdc_number,
        specialty=profile.specialty,
        title=profile.title,
        qualification=profile.qualification,
        experience_years=profile.experience_years,
        rating=profile.rating,
        review_count=profile.review_count,
        base_fee_pkr=profile.base_fee_pkr,
        availability_label=profile.availability_label,
        verification_status=profile.verification_status,
        rejection_reason=profile.rejection_reason,
        registration_fee_paid=profile.registration_fee_paid,
        registration_fee_refunded=profile.registration_fee_refunded,
        accepting_bookings=profile.accepting_bookings,
        bank_name=profile.bank_name,
        account_title=profile.account_title or user.full_name,
        iban=profile.iban,
        masked_bank_account=mask_bank_account(profile.bank_name, profile.iban),
        booking_alerts_enabled=profile.booking_alerts_enabled,
        payout_alerts_enabled=profile.payout_alerts_enabled,
        email_summary_enabled=profile.email_summary_enabled,
    )


@router.post("/patient/request-otp", response_model=PatientOtpRequestResponse)
def request_patient_otp(
    payload: PatientOtpRequest,
    db: Session = Depends(get_db),
) -> PatientOtpRequestResponse:
    try:
        phone = normalize_pk_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    existing = db.execute(select(User).where(User.phone == phone)).scalar_one_or_none()
    if existing is not None and existing.role != UserRole.PATIENT.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This mobile number is already registered to a non-patient account.",
        )

    is_dev = settings.app_env.lower() == "development"
    code = "123456" if is_dev else f"{secrets.randbelow(1_000_000):06d}"
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)

    otp = OtpCode(
        phone=phone,
        code=code,
        purpose="patient_auth",
        expires_at=expires_at,
    )
    db.add(otp)
    db.commit()

    print(f"[HOME CARE OTP] Phone: {phone} | Code: {code} (valid 5 min)")

    return PatientOtpRequestResponse(
        message="OTP sent successfully.",
        phone=phone,
        is_existing_user=existing is not None,
        expires_in_seconds=300,
        dev_otp=code if is_dev else None,
    )


@router.post("/patient/verify-otp", response_model=PatientAuthResponse)
def verify_patient_otp(
    payload: PatientOtpVerifyRequest,
    db: Session = Depends(get_db),
) -> PatientAuthResponse:
    try:
        phone = normalize_pk_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    now = datetime.now(timezone.utc)
    otp = db.execute(
        select(OtpCode)
        .where(
            OtpCode.phone == phone,
            OtpCode.code == payload.code,
            OtpCode.used.is_(False),
            OtpCode.expires_at >= now,
        )
        .order_by(OtpCode.created_at.desc())
    ).scalars().first()

    if otp is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP code.",
        )

    user = db.execute(select(User).where(User.phone == phone)).scalar_one_or_none()
    if user is None:
        if not payload.full_name or len(payload.full_name.strip()) < 2:
            raise HTTPException(
                status_code=422,
                detail="Full name is required to create a new patient account.",
            )
        if not payload.email:
            raise HTTPException(
                status_code=422,
                detail="Email address is required for appointment reminders.",
            )

        email_taken = db.execute(
            select(User).where(User.email == payload.email)
        ).scalar_one_or_none()
        if email_taken is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        user = User(
            role=UserRole.PATIENT.value,
            full_name=payload.full_name.strip(),
            email=payload.email,
            phone=phone,
            city=payload.city.strip() or "Lahore",
            password_hash=(
                hash_password(payload.optional_password)
                if payload.optional_password
                else None
            ),
            has_optional_password=payload.optional_password is not None,
        )
        db.add(user)
    elif user.role != UserRole.PATIENT.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This phone belongs to a non-patient account.",
        )

    otp.used = True
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.role)
    return PatientAuthResponse(
        access_token=token,
        patient=serialize_patient(user),
    )


@router.post("/patient/login-password", response_model=PatientAuthResponse)
def login_patient_password(
    payload: PatientPasswordLoginRequest,
    db: Session = Depends(get_db),
) -> PatientAuthResponse:
    raw = payload.identifier.strip()
    user: User | None = None

    if "@" in raw:
        user = db.execute(
            select(User).where(User.email == raw.lower())
        ).scalar_one_or_none()
    else:
        try:
            phone = normalize_pk_phone(raw)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        user = db.execute(select(User).where(User.phone == phone)).scalar_one_or_none()

    if (
        user is None
        or user.role != UserRole.PATIENT.value
        or not user.password_hash
        or not verify_password(payload.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials, or no optional password is set for this patient.",
        )

    token = create_access_token(user.id, user.role)
    return PatientAuthResponse(
        access_token=token,
        patient=serialize_patient(user),
    )


@router.post(
    "/doctor/register",
    response_model=DoctorAuthResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_doctor(
    payload: DoctorRegisterRequest,
    db: Session = Depends(get_db),
) -> DoctorAuthResponse:
    try:
        phone = normalize_pk_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    pmdc = payload.pmdc_number.strip().upper()

    if db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email is already registered.")
    if db.execute(select(User).where(User.phone == phone)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Phone number is already registered.")
    if db.execute(
        select(DoctorProfile).where(DoctorProfile.pmdc_number == pmdc)
    ).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="PMDC number is already registered.")

    entered_name = payload.full_name.strip()
    formatted_name = (
        entered_name if entered_name.lower().startswith("dr.") else f"Dr. {entered_name}"
    )

    user = User(
        role=UserRole.DOCTOR.value,
        full_name=formatted_name,
        email=payload.email,
        phone=phone,
        city=payload.city.strip() or "Lahore",
        password_hash=hash_password(payload.password),
        has_optional_password=True,
    )
    db.add(user)
    db.flush()

    profile = DoctorProfile(
        user_id=user.id,
        pmdc_number=pmdc,
        specialty=payload.specialty.strip(),
        title=f"Consultant {payload.specialty.strip()}",
        qualification="MBBS",
        experience_years=5,
        rating=5.0,
        review_count=0,
        base_fee_pkr=2000,
        availability_label="Schedule pending verification",
        verification_status=VerificationStatus.PENDING_REVIEW.value,
        registration_fee_paid=False,
        registration_fee_refunded=False,
        accepting_bookings=False,
        account_title=formatted_name,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)

    token = create_access_token(user.id, user.role)
    return DoctorAuthResponse(
        access_token=token,
        doctor=serialize_doctor(profile),
    )


@router.post("/doctor/login", response_model=DoctorAuthResponse)
def login_doctor(
    payload: EmailPasswordLoginRequest,
    db: Session = Depends(get_db),
) -> DoctorAuthResponse:
    user = db.execute(
        select(User).where(User.email == payload.email)
    ).scalar_one_or_none()

    if (
        user is None
        or user.role != UserRole.DOCTOR.value
        or user.doctor_profile is None
        or not user.password_hash
        or not verify_password(payload.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid doctor email or password.",
        )

    token = create_access_token(user.id, user.role)
    return DoctorAuthResponse(
        access_token=token,
        doctor=serialize_doctor(user.doctor_profile),
    )


@router.post("/admin/login", response_model=AdminAuthResponse)
def login_admin(
    payload: EmailPasswordLoginRequest,
    db: Session = Depends(get_db),
) -> AdminAuthResponse:
    user = db.execute(
        select(User).where(User.email == payload.email)
    ).scalar_one_or_none()

    if (
        user is None
        or user.role != UserRole.ADMIN.value
        or not user.password_hash
        or not verify_password(payload.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator email or password.",
        )

    token = create_access_token(user.id, user.role)
    return AdminAuthResponse(
        access_token=token,
        admin_id=user.id,
        name=user.full_name,
        email=user.email,
    )