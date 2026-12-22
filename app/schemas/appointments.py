from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class AppointmentCreateRequest(BaseModel):
    doctor_id: str = Field(..., examples=["doc_001"])
    clinic_id: str = Field(..., examples=["cl_001a"])
    date_iso: str = Field(..., examples=["2026-12-22"])
    time_slot_pkt: str = Field(..., examples=["10:30 AM"])
    visit_reason: str | None = Field(
        default=None,
        max_length=500,
        examples=["Routine blood pressure & ECG follow-up"],
    )

    @field_validator("date_iso")
    @classmethod
    def check_date_iso(cls, v: str) -> str:
        cleaned = v.strip()
        try:
            datetime.strptime(cleaned, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("date_iso must use YYYY-MM-DD format.") from exc
        return cleaned


class AppointmentPayRequest(BaseModel):
    payment_method: str = Field(
        default="Debit / Credit Card",
        examples=["JazzCash"],
    )


class AppointmentOut(BaseModel):
    id: str
    patient_id: str
    patient_name: str
    doctor_id: str
    doctor_name: str
    doctor_title: str
    doctor_qualification: str
    doctor_photo_url: str | None = None
    clinic_id: str | None = None
    hospital_name: str
    address: str
    city: str
    date_iso: str
    time_slot_pkt: str
    fee_pkr: int
    visit_reason: str | None = None
    status: str
    paid: bool
    payment_method: str | None = None
    cancelled_by: str | None = None
    platform_commission_pkr: float
    doctor_net_payout_pkr: float
    patient_refund_pkr: float
    admin_retained_pkr: float
    requested_at: datetime
    expires_at: datetime
    paid_at: datetime | None = None


class AppointmentActionResponse(BaseModel):
    message: str
    appointment: AppointmentOut


class PayoutBatchOut(BaseModel):
    id: str
    period_label: str
    visits_count: int
    gross_pkr: int
    commission_pkr: float
    refund_adjustments_pkr: float
    net_pkr: float
    status: str
    masked_bank_account: str
    paid_at: datetime | None = None


class DoctorPayoutSummaryOut(BaseModel):
    doctor_id: str
    next_payout_date_label: str
    gross_bookings_pkr: int
    platform_commission_pkr: float
    refund_adjustments_pkr: float
    net_payout_pkr: float
    bank_name: str
    account_title: str
    masked_bank_account: str
    history: list[PayoutBatchOut]


class AdminDoctorCycleOut(BaseModel):
    doctor_id: str
    doctor_name: str
    pmdc_number: str
    specialty: str
    visits_count: int
    gross_pkr: int
    commission_pkr: float
    refund_adjustments_pkr: float
    net_pkr: float
    bank_name: str
    account_title: str
    masked_bank_account: str


class AdminPayoutBatchItemOut(PayoutBatchOut):
    doctor_id: str
    doctor_name: str
    pmdc_number: str


class AdminPayoutOverviewOut(BaseModel):
    current_cycle_gross_pkr: int
    current_cycle_commission_pkr: float
    current_cycle_refunds_pkr: float
    current_cycle_net_pkr: float
    historical_gross_pkr: int
    historical_commission_pkr: float
    historical_net_pkr: float
    total_batches_count: int
    upcoming_doctors: list[AdminDoctorCycleOut]
    history: list[AdminPayoutBatchItemOut]