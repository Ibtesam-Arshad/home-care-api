import re

from pydantic import BaseModel, Field, field_validator

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_email(value: str) -> str:
    cleaned = value.strip().lower()
    if not EMAIL_REGEX.match(cleaned):
        raise ValueError("Enter a valid email address.")
    return cleaned


# ---- Patient Auth ----

class PatientOtpRequest(BaseModel):
    phone: str = Field(..., examples=["+92 300 1234567"])


class PatientOtpRequestResponse(BaseModel):
    message: str
    phone: str
    is_existing_user: bool
    expires_in_seconds: int
    dev_otp: str | None = None


class PatientOtpVerifyRequest(BaseModel):
    phone: str = Field(..., examples=["+92 300 1234567"])
    code: str = Field(..., min_length=6, max_length=6, examples=["123456"])
    # Required only when registering a brand-new patient account
    full_name: str | None = None
    email: str | None = None
    city: str = "Lahore"
    optional_password: str | None = Field(default=None, min_length=8)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str | None) -> str | None:
        return _validate_email(v) if v is not None and v.strip() != "" else None


class PatientPasswordLoginRequest(BaseModel):
    identifier: str = Field(
        ...,
        description="Registered phone number or email address",
        examples=["+92 300 1234567"],
    )
    password: str = Field(..., min_length=8, examples=["HomeCare123"])


# ---- Doctor & Admin Auth ----

class DoctorRegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=3, examples=["Dr. Ayesha Malik"])
    email: str = Field(..., examples=["ayesha.malik@homecare.pk"])
    phone: str = Field(..., examples=["+92 300 9988112"])
    pmdc_number: str = Field(..., min_length=5, examples=["PMDC-77881-P"])
    specialty: str = Field(..., examples=["Cardiology"])
    city: str = Field(default="Lahore", examples=["Lahore"])
    password: str = Field(..., min_length=8, examples=["HomeCare123"])

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email(v)


class EmailPasswordLoginRequest(BaseModel):
    email: str = Field(..., examples=["ahmed.raza@homecare.pk"])
    password: str = Field(..., min_length=8, examples=["HomeCare123"])

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email(v)


# ---- Profile Responses & Updates ----

class PatientProfileOut(BaseModel):
    id: str
    role: str
    name: str
    email: str
    phone: str
    city: str
    photo_url: str | None = None
    has_optional_password: bool
    appointment_updates_enabled: bool
    appointment_reminders_enabled: bool
    news_enabled: bool


class DoctorProfileOut(BaseModel):
    id: str
    user_id: str
    role: str
    name: str
    email: str
    phone: str
    city: str
    photo_url: str | None = None
    pmdc_number: str
    specialty: str
    title: str
    qualification: str
    experience_years: int
    rating: float
    review_count: int
    base_fee_pkr: int
    availability_label: str
    verification_status: str
    rejection_reason: str | None = None
    registration_fee_paid: bool
    registration_fee_refunded: bool
    accepting_bookings: bool
    bank_name: str
    account_title: str
    iban: str
    masked_bank_account: str
    booking_alerts_enabled: bool
    payout_alerts_enabled: bool
    email_summary_enabled: bool


class PatientAuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    patient: PatientProfileOut


class DoctorAuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    doctor: DoctorProfileOut


class AdminAuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    admin_id: str
    name: str
    email: str


class PatientProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2)
    email: str | None = None
    phone: str | None = None
    city: str | None = None
    appointment_updates_enabled: bool | None = None
    appointment_reminders_enabled: bool | None = None
    news_enabled: bool | None = None

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str | None) -> str | None:
        return _validate_email(v) if v is not None else None


class DoctorProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3)
    email: str | None = None
    phone: str | None = None
    city: str | None = None
    specialty: str | None = None
    title: str | None = None
    qualification: str | None = None
    experience_years: int | None = Field(default=None, ge=0, le=60)
    accepting_bookings: bool | None = None
    bank_name: str | None = None
    account_title: str | None = None
    iban: str | None = None
    booking_alerts_enabled: bool | None = None
    payout_alerts_enabled: bool | None = None
    email_summary_enabled: bool | None = None

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str | None) -> str | None:
        return _validate_email(v) if v is not None else None


class PasswordUpdateRequest(BaseModel):
    current_password: str | None = None
    new_password: str = Field(..., min_length=8)