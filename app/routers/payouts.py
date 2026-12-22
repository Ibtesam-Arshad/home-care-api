from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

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
from app.schemas.appointments import (
    AdminDoctorCycleOut,
    AdminPayoutBatchItemOut,
    AdminPayoutOverviewOut,
    DoctorPayoutSummaryOut,
    PayoutBatchOut,
)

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


@admin_payouts_router.get("/overview", response_model=AdminPayoutOverviewOut)
def get_admin_payout_overview(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminPayoutOverviewOut:
    doctors = db.execute(
        select(DoctorProfile)
        .options(joinedload(DoctorProfile.user))
        .order_by(DoctorProfile.created_at.asc())
    ).scalars().all()
    doctor_map = {doc.id: doc for doc in doctors}

    upcoming: list[AdminDoctorCycleOut] = []
    cycle_gross = 0
    cycle_commission = 0.0
    cycle_refunds = 0.0
    cycle_net = 0.0

    for doc in doctors:
        visits, gross, commission, refunds, net = _compute_cycle_totals(db, doc.id)
        if gross <= 0 and refunds <= 0:
            continue

        cycle_gross += gross
        cycle_commission += commission
        cycle_refunds += refunds
        cycle_net += net

        upcoming.append(
            AdminDoctorCycleOut(
                doctor_id=doc.id,
                doctor_name=doc.user.full_name,
                pmdc_number=doc.pmdc_number,
                specialty=doc.specialty,
                visits_count=visits,
                gross_pkr=gross,
                commission_pkr=commission,
                refund_adjustments_pkr=refunds,
                net_pkr=net,
                bank_name=doc.bank_name,
                account_title=doc.account_title or doc.user.full_name,
                masked_bank_account=mask_bank_account(doc.bank_name, doc.iban),
            )
        )

    batches = db.execute(
        select(PayoutBatch).order_by(PayoutBatch.created_at.desc())
    ).scalars().all()

    history: list[AdminPayoutBatchItemOut] = []
    hist_gross = 0
    hist_commission = 0.0
    hist_net = 0.0

    for b in batches:
        doc = doctor_map.get(b.doctor_id)
        hist_gross += b.gross_pkr
        hist_commission += b.commission_pkr
        hist_net += b.net_pkr
        history.append(
            AdminPayoutBatchItemOut(
                id=b.id,
                doctor_id=b.doctor_id,
                doctor_name=doc.user.full_name if doc else b.doctor_id,
                pmdc_number=doc.pmdc_number if doc else "-",
                period_label=b.period_label,
                visits_count=b.visits_count,
                gross_pkr=b.gross_pkr,
                commission_pkr=b.commission_pkr,
                refund_adjustments_pkr=b.refund_adjustments_pkr,
                net_pkr=b.net_pkr,
                status=b.status,
                masked_bank_account=b.masked_bank_account,
                paid_at=b.paid_at,
            )
        )

    return AdminPayoutOverviewOut(
        current_cycle_gross_pkr=cycle_gross,
        current_cycle_commission_pkr=round(cycle_commission, 2),
        current_cycle_refunds_pkr=round(cycle_refunds, 2),
        current_cycle_net_pkr=round(cycle_net, 2),
        historical_gross_pkr=hist_gross,
        historical_commission_pkr=round(hist_commission, 2),
        historical_net_pkr=round(hist_net, 2),
        total_batches_count=len(history),
        upcoming_doctors=upcoming,
        history=history,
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