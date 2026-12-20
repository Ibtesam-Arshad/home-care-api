from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _new_id() -> str:
    return str(uuid.uuid4())


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class UserRole(StrEnum):
    PATIENT = "patient"
    DOCTOR = "doctor"
    ADMIN = "admin"


class VerificationStatus(StrEnum):
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"


class DocumentType(StrEnum):
    PMDC_LICENSE = "pmdc_license"
    CNIC_FRONT = "cnic_front"
    CNIC_BACK = "cnic_back"
    DEGREE_CERTIFICATE = "degree_certificate"


class AppointmentStatus(StrEnum):
    REQUESTED = "requested"
    APPROVED = "approved"
    CONFIRMED = "confirmed"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"
    EXPIRED = "expired"


class CancelledBy(StrEnum):
    PATIENT = "patient"
    DOCTOR = "doctor"
    SYSTEM = "system"


class PayoutStatus(StrEnum):
    SCHEDULED = "scheduled"
    PROCESSING = "processing"
    PAID = "paid"


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    role: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    city: Mapped[str] = mapped_column(String(80), nullable=False, default="Lahore")
    photo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Optional for patients (OTP-first), required for doctors & admins
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    has_optional_password: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Notification preferences
    appointment_updates_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    appointment_reminders_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    news_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False
    )

    doctor_profile: Mapped[DoctorProfile | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    patient_appointments: Mapped[list[Appointment]] = relationship(
        back_populates="patient", cascade="all, delete-orphan"
    )
    saved_doctors: Mapped[list[SavedDoctor]] = relationship(
        back_populates="patient", cascade="all, delete-orphan"
    )


class OtpCode(Base):
    __tablename__ = "otp_codes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    phone: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(10), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False, default="patient_auth")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)


class DoctorProfile(Base):
    __tablename__ = "doctor_profiles"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    pmdc_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    specialty: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    qualification: Mapped[str] = mapped_column(String(180), nullable=False)
    experience_years: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    rating: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    review_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    base_fee_pkr: Mapped[int] = mapped_column(Integer, default=2000, nullable=False)
    availability_label: Mapped[str] = mapped_column(
        String(120), default="Schedule pending verification", nullable=False
    )

    # PMDC verification & PKR 5,000 fee gate
    verification_status: Mapped[str] = mapped_column(
        String(32), default=VerificationStatus.PENDING_REVIEW.value, nullable=False, index=True
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    registration_fee_paid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    registration_fee_refunded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    accepting_bookings: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Payout bank account & doctor notification settings
    bank_name: Mapped[str] = mapped_column(String(120), default="HBL (Habib Bank Limited)", nullable=False)
    account_title: Mapped[str] = mapped_column(String(140), default="", nullable=False)
    iban: Mapped[str] = mapped_column(String(34), default="", nullable=False)
    booking_alerts_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    payout_alerts_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    email_summary_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="doctor_profile")
    clinics: Mapped[list[HospitalClinic]] = relationship(
        back_populates="doctor", cascade="all, delete-orphan"
    )
    documents: Mapped[list[VerificationDocument]] = relationship(
        back_populates="doctor", cascade="all, delete-orphan"
    )
    appointments: Mapped[list[Appointment]] = relationship(
        back_populates="doctor", cascade="all, delete-orphan"
    )
    payout_batches: Mapped[list[PayoutBatch]] = relationship(
        back_populates="doctor", cascade="all, delete-orphan"
    )


class VerificationDocument(Base):
    __tablename__ = "verification_documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    doctor_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("doctor_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doc_type: Mapped[str] = mapped_column(String(32), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False, default="application/pdf")
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)

    doctor: Mapped[DoctorProfile] = relationship(back_populates="documents")


class HospitalClinic(Base):
    __tablename__ = "hospital_clinics"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    doctor_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("doctor_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    fee_pkr: Mapped[int] = mapped_column(Integer, nullable=False)
    days_label: Mapped[str] = mapped_column(String(80), nullable=False)
    hours_label: Mapped[str] = mapped_column(String(80), nullable=False)
    slots_pkt: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    closed_weekday: Mapped[str] = mapped_column(String(16), nullable=False, default="Sun")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)

    doctor: Mapped[DoctorProfile] = relationship(back_populates="clinics")
    appointments: Mapped[list[Appointment]] = relationship(back_populates="clinic")


class SavedDoctor(Base):
    __tablename__ = "saved_doctors"
    __table_args__ = (
        UniqueConstraint("patient_id", "doctor_id", name="uq_saved_patient_doctor"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    patient_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doctor_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("doctor_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)

    patient: Mapped[User] = relationship(back_populates="saved_doctors")


class Appointment(Base):
    __tablename__ = "appointments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    patient_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doctor_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("doctor_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    clinic_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("hospital_clinics.id", ondelete="SET NULL"), nullable=True
    )

    # Snapshot fields so historical records stay intact even if a clinic is edited/removed
    hospital_name: Mapped[str] = mapped_column(String(160), nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False)

    date_iso: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    time_slot_pkt: Mapped[str] = mapped_column(String(32), nullable=False)
    fee_pkr: Mapped[int] = mapped_column(Integer, nullable=False)
    visit_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(
        String(32), default=AppointmentStatus.REQUESTED.value, nullable=False, index=True
    )
    paid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    payment_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cancelled_by: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Financial ledger snapshots (5% commission, 75%/25% patient cancel, 100% doctor cancel)
    platform_commission_pkr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    doctor_net_payout_pkr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    patient_refund_pkr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    admin_retained_pkr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False
    )

    patient: Mapped[User] = relationship(back_populates="patient_appointments")
    doctor: Mapped[DoctorProfile] = relationship(back_populates="appointments")
    clinic: Mapped[HospitalClinic | None] = relationship(back_populates="appointments")


class PayoutBatch(Base):
    __tablename__ = "payout_batches"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    doctor_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("doctor_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    period_label: Mapped[str] = mapped_column(String(120), nullable=False)
    visits_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    gross_pkr: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    commission_pkr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    refund_adjustments_pkr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    net_pkr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default=PayoutStatus.PAID.value, nullable=False)
    masked_bank_account: Mapped[str] = mapped_column(String(80), nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)

    doctor: Mapped[DoctorProfile] = relationship(back_populates="payout_batches")