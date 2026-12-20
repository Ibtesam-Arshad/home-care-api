from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.auth import DoctorProfileOut


class VerificationDocumentOut(BaseModel):
    id: str
    doc_type: str
    file_name: str
    mime_type: str
    file_size_bytes: int
    uploaded_at: datetime


class VerificationStatusOut(BaseModel):
    doctor_id: str
    doctor_name: str
    pmdc_number: str
    specialty: str
    verification_status: str
    rejection_reason: str | None = None
    registration_fee_paid: bool
    registration_fee_refunded: bool
    accepting_bookings: bool
    required_docs_ready: bool
    missing_required_docs: list[str]
    documents: list[VerificationDocumentOut]


class RegistrationFeePaymentRequest(BaseModel):
    payment_method: str = Field(
        default="Debit / Credit Card",
        examples=["JazzCash"],
    )


class RegistrationFeePaymentResponse(BaseModel):
    message: str
    amount_pkr: int = 5000
    payment_method: str
    refundable_if_rejected: bool = True
    verification_status: str
    doctor: DoctorProfileOut


class AdminRejectVerificationRequest(BaseModel):
    reason: str = Field(
        ...,
        min_length=8,
        examples=[
            "PMDC license certificate image was blurry. Please upload a clearer scan."
        ],
    )


class AdminVerificationItemOut(BaseModel):
    doctor_id: str
    name: str
    email: str
    phone: str
    city: str
    pmdc_number: str
    specialty: str
    verification_status: str
    rejection_reason: str | None = None
    registration_fee_paid: bool
    registration_fee_refunded: bool
    documents: list[VerificationDocumentOut]