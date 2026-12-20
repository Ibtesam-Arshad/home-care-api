from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_current_user, require_doctor, require_patient
from app.models.models import (
    Appointment,
    AppointmentStatus,
    CancelledBy,
    DoctorProfile,
    HospitalClinic,
    User,
    UserRole,
    VerificationStatus,
)
from app.schemas.appointments import (
    AppointmentActionResponse,
    AppointmentCreateRequest,
    AppointmentOut,
    AppointmentPayRequest,
)

router = APIRouter(prefix="/appointments", tags=["Appointments & Booking"])

PLATFORM_COMMISSION_RATE = 0.05
PATIENT_CANCEL_REFUND_RATE = 0.75
ADMIN_CANCEL_RETAIN_RATE = 0.25

ALLOWED_PAYMENT_METHODS = {
    "Debit / Credit Card",
    "JazzCash",
    "Easypaisa",
    "Bank Transfer",
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def expire_stale_requests(db: Session) -> int:
    """Auto-expires any unanswered requested appointments past their 24h window."""
    now = _utc_now()
    stale = db.execute(
        select(Appointment).where(
            Appointment.status == AppointmentStatus.REQUESTED.value,
            Appointment.expires_at <= now,
        )
    ).scalars().all()

    if not stale:
        return 0

    for apt in stale:
        apt.status = AppointmentStatus.EXPIRED.value
        apt.cancelled_by = CancelledBy.SYSTEM.value
        apt.platform_commission_pkr = 0.0
        apt.doctor_net_payout_pkr = 0.0
        apt.patient_refund_pkr = 0.0
        apt.admin_retained_pkr = 0.0

    db.commit()
    return len(stale)


def _serialize_appointment(apt: Appointment) -> AppointmentOut:
    doc_user = apt.doctor.user
    return AppointmentOut(
        id=apt.id,
        patient_id=apt.patient_id,
        patient_name=apt.patient.full_name,
        doctor_id=apt.doctor_id,
        doctor_name=doc_user.full_name,
        doctor_title=apt.doctor.title,
        doctor_qualification=apt.doctor.qualification,
        doctor_photo_url=doc_user.photo_url,
        clinic_id=apt.clinic_id,
        hospital_name=apt.hospital_name,
        address=apt.address,
        city=apt.city,
        date_iso=apt.date_iso,
        time_slot_pkt=apt.time_slot_pkt,
        fee_pkr=apt.fee_pkr,
        visit_reason=apt.visit_reason,
        status=apt.status,
        paid=apt.paid,
        payment_method=apt.payment_method,
        cancelled_by=apt.cancelled_by,
        platform_commission_pkr=apt.platform_commission_pkr,
        doctor_net_payout_pkr=apt.doctor_net_payout_pkr,
        patient_refund_pkr=apt.patient_refund_pkr,
        admin_retained_pkr=apt.admin_retained_pkr,
        requested_at=apt.requested_at,
        expires_at=apt.expires_at,
        paid_at=apt.paid_at,
    )


def _load_appointment(db: Session, appointment_id: str) -> Appointment | None:
    return db.execute(
        select(Appointment)
        .options(
            joinedload(Appointment.patient),
            joinedload(Appointment.doctor).joinedload(DoctorProfile.user),
        )
        .where(Appointment.id == appointment_id)
    ).scalar_one_or_none()


# ---- Patient Booking & Listings ----

@router.post(
    "",
    response_model=AppointmentActionResponse,
    status_code=status.HTTP_201_CREATED,
)
def request_appointment(
    payload: AppointmentCreateRequest,
    patient: User = Depends(require_patient),
    db: Session = Depends(get_db),
) -> AppointmentActionResponse:
    expire_stale_requests(db)

    doctor = db.execute(
        select(DoctorProfile)
        .options(joinedload(DoctorProfile.user))
        .where(DoctorProfile.id == payload.doctor_id)
    ).scalar_one_or_none()

    if doctor is None or doctor.verification_status != VerificationStatus.APPROVED.value:
        raise HTTPException(
            status_code=404,
            detail="Verified doctor not found.",
        )
    if not doctor.accepting_bookings:
        raise HTTPException(
            status_code=400,
            detail="This doctor is temporarily not accepting new bookings.",
        )

    clinic = db.execute(
        select(HospitalClinic).where(
            HospitalClinic.id == payload.clinic_id,
            HospitalClinic.doctor_id == doctor.id,
        )
    ).scalar_one_or_none()
    if clinic is None or not clinic.is_active:
        raise HTTPException(
            status_code=404,
            detail="Selected hospital clinic is not available for booking.",
        )

    # Validate selected slot against the clinic's configured PKT slots
    slot_lookup = {s.strip().upper(): s.strip() for s in (clinic.slots_pkt or [])}
    normalized_slot = payload.time_slot_pkt.strip().upper()
    if normalized_slot not in slot_lookup:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid time slot. Choose one of: {', '.join(clinic.slots_pkt)}.",
        )
    canonical_slot = slot_lookup[normalized_slot]

    # Prevent double-booking the same clinic slot
    duplicate = db.execute(
        select(Appointment).where(
            Appointment.doctor_id == doctor.id,
            Appointment.clinic_id == clinic.id,
            Appointment.date_iso == payload.date_iso,
            Appointment.time_slot_pkt == canonical_slot,
            Appointment.status.in_(
                [
                    AppointmentStatus.REQUESTED.value,
                    AppointmentStatus.APPROVED.value,
                    AppointmentStatus.CONFIRMED.value,
                ]
            ),
        )
    ).scalar_one_or_none()
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This time slot is already requested or booked. Please choose another slot.",
        )

    now = _utc_now()
    fee = clinic.fee_pkr
    commission = round(fee * PLATFORM_COMMISSION_RATE, 2)
    net_payout = round(fee - commission, 2)
    trimmed_reason = payload.visit_reason.strip() if payload.visit_reason else None

    apt = Appointment(
        patient_id=patient.id,
        doctor_id=doctor.id,
        clinic_id=clinic.id,
        hospital_name=clinic.name,
        address=clinic.address,
        city=clinic.city,
        date_iso=payload.date_iso,
        time_slot_pkt=canonical_slot,
        fee_pkr=fee,
        visit_reason=trimmed_reason or None,
        status=AppointmentStatus.REQUESTED.value,
        paid=False,
        platform_commission_pkr=commission,
        doctor_net_payout_pkr=net_payout,
        requested_at=now,
        expires_at=now + timedelta(hours=24),
    )
    db.add(apt)
    db.commit()

    loaded = _load_appointment(db, apt.id)
    assert loaded is not None

    return AppointmentActionResponse(
        message="Appointment request sent. Payment is not required until the doctor approves (24h response window).",
        appointment=_serialize_appointment(loaded),
    )


@router.get("/patient", response_model=list[AppointmentOut])
def list_patient_appointments(
    status_filter: str | None = Query(default=None),
    patient: User = Depends(require_patient),
    db: Session = Depends(get_db),
) -> list[AppointmentOut]:
    expire_stale_requests(db)

    stmt = (
        select(Appointment)
        .options(
            joinedload(Appointment.patient),
            joinedload(Appointment.doctor).joinedload(DoctorProfile.user),
        )
        .where(Appointment.patient_id == patient.id)
        .order_by(Appointment.requested_at.desc())
    )
    if status_filter:
        stmt = stmt.where(Appointment.status == status_filter.strip().lower())

    rows = db.execute(stmt).scalars().all()
    return [_serialize_appointment(a) for a in rows]


@router.get("/doctor", response_model=list[AppointmentOut])
def list_doctor_appointments(
    status_filter: str | None = Query(default=None),
    doctor: DoctorProfile = Depends(require_doctor),
    db: Session = Depends(get_db),
) -> list[AppointmentOut]:
    expire_stale_requests(db)

    stmt = (
        select(Appointment)
        .options(
            joinedload(Appointment.patient),
            joinedload(Appointment.doctor).joinedload(DoctorProfile.user),
        )
        .where(Appointment.doctor_id == doctor.id)
        .order_by(Appointment.requested_at.desc())
    )
    if status_filter:
        stmt = stmt.where(Appointment.status == status_filter.strip().lower())

    rows = db.execute(stmt).scalars().all()
    return [_serialize_appointment(a) for a in rows]


# ---- Doctor Approval, Completion & No-Show ----

@router.post("/{appointment_id}/approve", response_model=AppointmentActionResponse)
def approve_appointment(
    appointment_id: str,
    doctor: DoctorProfile = Depends(require_doctor),
    db: Session = Depends(get_db),
) -> AppointmentActionResponse:
    expire_stale_requests(db)

    apt = _load_appointment(db, appointment_id)
    if apt is None or apt.doctor_id != doctor.id:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    if apt.status != AppointmentStatus.REQUESTED.value:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot approve an appointment with status '{apt.status}'.",
        )

    apt.status = AppointmentStatus.APPROVED.value
    db.commit()
    db.refresh(apt)

    return AppointmentActionResponse(
        message="Appointment approved. Patient can now complete online payment to confirm.",
        appointment=_serialize_appointment(apt),
    )


@router.post("/{appointment_id}/pay", response_model=AppointmentActionResponse)
def pay_for_appointment(
    appointment_id: str,
    payload: AppointmentPayRequest,
    patient: User = Depends(require_patient),
    db: Session = Depends(get_db),
) -> AppointmentActionResponse:
    expire_stale_requests(db)

    method = payload.payment_method.strip()
    if method not in ALLOWED_PAYMENT_METHODS:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported payment method. Choose from: {', '.join(sorted(ALLOWED_PAYMENT_METHODS))}.",
        )

    apt = _load_appointment(db, appointment_id)
    if apt is None or apt.patient_id != patient.id:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    if apt.status != AppointmentStatus.APPROVED.value or apt.paid:
        raise HTTPException(
            status_code=400,
            detail="Payment is only allowed after the doctor approves the request.",
        )

    apt.paid = True
    apt.payment_method = method
    apt.paid_at = _utc_now()
    apt.status = AppointmentStatus.CONFIRMED.value
    apt.platform_commission_pkr = round(apt.fee_pkr * PLATFORM_COMMISSION_RATE, 2)
    apt.doctor_net_payout_pkr = round(apt.fee_pkr - apt.platform_commission_pkr, 2)

    db.commit()
    db.refresh(apt)

    print(
        f"[HOME CARE EMAIL] Confirmation & 24h reminder scheduled for {patient.email} "
        f"| {apt.doctor.user.full_name} @ {apt.hospital_name} ({apt.date_iso} {apt.time_slot_pkt} PKT)"
    )

    return AppointmentActionResponse(
        message="Payment successful! Appointment confirmed and reminder email scheduled.",
        appointment=_serialize_appointment(apt),
    )


@router.post("/{appointment_id}/complete", response_model=AppointmentActionResponse)
def complete_appointment(
    appointment_id: str,
    doctor: DoctorProfile = Depends(require_doctor),
    db: Session = Depends(get_db),
) -> AppointmentActionResponse:
    apt = _load_appointment(db, appointment_id)
    if apt is None or apt.doctor_id != doctor.id:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    if apt.status != AppointmentStatus.CONFIRMED.value or not apt.paid:
        raise HTTPException(
            status_code=400,
            detail="Only confirmed (paid) appointments can be marked as completed.",
        )

    apt.status = AppointmentStatus.COMPLETED.value
    db.commit()
    db.refresh(apt)

    return AppointmentActionResponse(
        message="Appointment marked as completed. Net earnings queued for Monday weekly payout.",
        appointment=_serialize_appointment(apt),
    )


@router.post("/{appointment_id}/no-show", response_model=AppointmentActionResponse)
def mark_patient_no_show(
    appointment_id: str,
    doctor: DoctorProfile = Depends(require_doctor),
    db: Session = Depends(get_db),
) -> AppointmentActionResponse:
    apt = _load_appointment(db, appointment_id)
    if apt is None or apt.doctor_id != doctor.id:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    if apt.status != AppointmentStatus.CONFIRMED.value or not apt.paid:
        raise HTTPException(
            status_code=400,
            detail="Only confirmed (paid) appointments can be marked as no-show.",
        )

    apt.status = AppointmentStatus.NO_SHOW.value
    apt.patient_refund_pkr = 0.0
    apt.admin_retained_pkr = 0.0
    db.commit()
    db.refresh(apt)

    return AppointmentActionResponse(
        message="Marked as patient no-show (no refund per policy).",
        appointment=_serialize_appointment(apt),
    )


# ---- Cancellation & Tiered Refund Engine (Patient 75%/25% | Doctor 100%) ----

@router.post("/{appointment_id}/cancel", response_model=AppointmentActionResponse)
def cancel_appointment(
    appointment_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AppointmentActionResponse:
    expire_stale_requests(db)

    apt = _load_appointment(db, appointment_id)
    if apt is None:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    is_patient = user.role == UserRole.PATIENT.value and apt.patient_id == user.id
    is_doctor = (
        user.role == UserRole.DOCTOR.value
        and user.doctor_profile is not None
        and apt.doctor_id == user.doctor_profile.id
    )
    if not (is_patient or is_doctor):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to cancel this appointment.",
        )

    if apt.status in {
        AppointmentStatus.COMPLETED.value,
        AppointmentStatus.CANCELLED.value,
        AppointmentStatus.NO_SHOW.value,
        AppointmentStatus.EXPIRED.value,
    }:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel an appointment with status '{apt.status}'.",
        )

    apt.status = AppointmentStatus.CANCELLED.value

    if is_patient:
        apt.cancelled_by = CancelledBy.PATIENT.value
        if apt.paid:
            apt.patient_refund_pkr = round(apt.fee_pkr * PATIENT_CANCEL_REFUND_RATE, 2)
            apt.admin_retained_pkr = round(apt.fee_pkr * ADMIN_CANCEL_RETAIN_RATE, 2)
            apt.platform_commission_pkr = 0.0
            apt.doctor_net_payout_pkr = 0.0
            msg = (
                f"Appointment cancelled. 75% refund (PKR {apt.patient_refund_pkr:.0f}) "
                f"initiated; 25% (PKR {apt.admin_retained_pkr:.0f}) retained by platform."
            )
        else:
            apt.patient_refund_pkr = 0.0
            apt.admin_retained_pkr = 0.0
            apt.platform_commission_pkr = 0.0
            apt.doctor_net_payout_pkr = 0.0
            msg = "Unpaid appointment request cancelled with zero charge."
    else:
        apt.cancelled_by = CancelledBy.DOCTOR.value
        if apt.paid:
            apt.patient_refund_pkr = float(apt.fee_pkr)
            apt.admin_retained_pkr = 0.0
            apt.platform_commission_pkr = 0.0
            apt.doctor_net_payout_pkr = 0.0
            msg = f"Appointment cancelled by doctor. 100% refund (PKR {apt.fee_pkr}) initiated to patient."
        else:
            apt.patient_refund_pkr = 0.0
            apt.admin_retained_pkr = 0.0
            apt.platform_commission_pkr = 0.0
            apt.doctor_net_payout_pkr = 0.0
            msg = "Appointment request declined with zero charge."

    db.commit()
    db.refresh(apt)

    return AppointmentActionResponse(
        message=msg,
        appointment=_serialize_appointment(apt),
    )