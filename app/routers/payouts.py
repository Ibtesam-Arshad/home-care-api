from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin, require_doctor
from app.core.security import mask_bank_account
from app.models.models import (
    Appointment,
    AppointmentStatus,
    DoctorProfile,
    PayoutBatch,
    PayoutStatus,
    User,
)
from app.routers.appointments import PLATFORM_COMMISSION_RATE
from app.schemas.appointments import DoctorPayoutSummaryOut, PayoutBatchOut

doctor_payouts_router = APIRouter(
    prefix="/payouts/doctor",
    tags=["Doctor Earnings & Payouts"],
)
admin_payouts_router = APIRouter(
    prefix="/admin/payouts",
    tags=["Admin Payouts"],
)


def _serialize_batch(batch: PayoutBatch) -> PayoutBatchOut:
    return PayoutBatchOut(
        id=batch.id,
        period_label=batch.period_label,
        visits_count=batch.visits_count,
        gross_pkr=batch.gross_pkr,
        commission_pkr=batch.commission_pkr,
        refund_adjustments_pkr=batch.refund_adjustments_pkr,
        net_pkr=batch.net_pkr,
        status=batch.status,
        masked_bank_account=batch.masked_bank_account,
        paid_at=batch.paid_at,
    )


def _compute_cycle_totals(
    db: Session,
    doctor_id: str,
) -> tuple[int, int, float, float, float]:
    appointments = db.execute(
        select(Appointment).where(
            Appointment.doctor_id == doctor_id,
            Appointment.paid.is_(True),
        )
    ).scalars().all()

    gross = 0
    eligible_visits = 0
    refunds = 0.0

    for apt in appointments:
        if apt.status in {
            AppointmentStatus.CONFIRMED.value,
            AppointmentStatus.COMPLETED.value,
            AppointmentStatus.NO_SHOW.value,
        }:
            gross += apt.fee_pkr
            eligible_visits += 1
        elif apt.status == AppointmentStatus.CANCELLED.value:
            refunds += apt.patient_refund_pkr

    commission = round(gross * PLATFORM_COMMISSION_RATE, 2)
    net = round(max(gross - commission, 0.0), 2)
    return eligible_visits, gross, commission, round(refunds, 2), net


@doctor_payouts_router.get("/summary", response_model=DoctorPayoutSummaryOut)
def get_doctor_payout_summary(
    doctor: DoctorProfile = Depends(require_doctor),
    db: Session = Depends(get_db),
) -> DoctorPayoutSummaryOut:
    _visits, gross, commission, refunds, net = _compute_cycle_totals(db, doctor.id)

    batches = db.execute(
        select(PayoutBatch)
        .where(PayoutBatch.doctor_id == doctor.id)
        .order_by(PayoutBatch.created_at.desc())
    ).scalars().all()

    return DoctorPayoutSummaryOut(
        doctor_id=doctor.id,
        next_payout_date_label="Every Monday (Automatic Bank Transfer)",
        gross_bookings_pkr=gross,
        platform_commission_pkr=commission,
        refund_adjustments_pkr=refunds,
        net_payout_pkr=net,
        bank_name=doctor.bank_name,
        account_title=doctor.account_title or doctor.user.full_name,
        masked_bank_account=mask_bank_account(doctor.bank_name, doctor.iban),
        history=[_serialize_batch(b) for b in batches],
    )


@admin_payouts_router.post("/run-weekly", response_model=list[PayoutBatchOut])
def run_weekly_payout_batch(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[PayoutBatchOut]:
    """Generates a weekly payout batch snapshot for doctors with settled earnings."""
    now = datetime.now(timezone.utc)
    period_label = f"{now.strftime('%a, %b %d')} · Weekly Batch"
    doctors = db.execute(select(DoctorProfile)).scalars().all()

    created: list[PayoutBatch] = []
    for doc in doctors:
        visits, gross, commission, refunds, net = _compute_cycle_totals(db, doc.id)
        if gross <= 0:
            continue

        batch = PayoutBatch(
            doctor_id=doc.id,
            period_label=period_label,
            visits_count=visits,
            gross_pkr=gross,
            commission_pkr=commission,
            refund_adjustments_pkr=refunds,
            net_pkr=net,
            status=PayoutStatus.PAID.value,
            masked_bank_account=mask_bank_account(doc.bank_name, doc.iban),
            paid_at=now,
        )
        db.add(batch)
        created.append(batch)

    db.commit()
    for batch in created:
        db.refresh(batch)

    return [_serialize_batch(b) for b in created]