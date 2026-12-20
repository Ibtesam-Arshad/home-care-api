from pydantic import BaseModel, Field, field_validator

VALID_WEEKDAYS = {"Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"}


def _clean_slots(slots: list[str]) -> list[str]:
    cleaned: list[str] = []
    for raw in slots:
        slot = raw.strip().upper()
        if slot and slot not in cleaned:
            cleaned.append(slot)
    if not cleaned:
        raise ValueError("Provide at least one PKT time slot (e.g. '5:00 PM').")
    return cleaned


def _validate_weekday(value: str) -> str:
    cleaned = value.strip().capitalize()[:3]
    if cleaned not in VALID_WEEKDAYS:
        raise ValueError(
            f"closed_weekday must be one of: {', '.join(sorted(VALID_WEEKDAYS))}."
        )
    return cleaned


class HospitalClinicOut(BaseModel):
    id: str
    doctor_id: str
    name: str
    address: str
    city: str
    fee_pkr: int
    days_label: str
    hours_label: str
    slots_pkt: list[str]
    closed_weekday: str
    is_active: bool


class HospitalClinicCreate(BaseModel):
    name: str = Field(..., min_length=3, examples=["Shaukat Khanum Clinic"])
    address: str = Field(..., min_length=4, examples=["Johar Town, Block R3"])
    city: str = Field(default="Lahore", min_length=2, examples=["Lahore"])
    fee_pkr: int = Field(..., ge=500, le=50000, examples=[3000])
    days_label: str = Field(default="Mon–Sat", min_length=2, examples=["Mon–Sat"])
    hours_label: str = Field(
        default="5:00 PM – 8:00 PM",
        min_length=3,
        examples=["5:00 PM – 8:00 PM"],
    )
    slots_pkt: list[str] = Field(
        ...,
        min_length=1,
        examples=[["5:00 PM", "6:00 PM", "7:00 PM"]],
    )
    closed_weekday: str = Field(default="Sun", examples=["Sun"])
    is_active: bool = True

    @field_validator("slots_pkt")
    @classmethod
    def check_slots(cls, v: list[str]) -> list[str]:
        return _clean_slots(v)

    @field_validator("closed_weekday")
    @classmethod
    def check_weekday(cls, v: str) -> str:
        return _validate_weekday(v)


class HospitalClinicUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3)
    address: str | None = Field(default=None, min_length=4)
    city: str | None = Field(default=None, min_length=2)
    fee_pkr: int | None = Field(default=None, ge=500, le=50000)
    days_label: str | None = Field(default=None, min_length=2)
    hours_label: str | None = Field(default=None, min_length=3)
    slots_pkt: list[str] | None = None
    closed_weekday: str | None = None
    is_active: bool | None = None

    @field_validator("slots_pkt")
    @classmethod
    def check_slots(cls, v: list[str] | None) -> list[str] | None:
        return _clean_slots(v) if v is not None else None

    @field_validator("closed_weekday")
    @classmethod
    def check_weekday(cls, v: str | None) -> str | None:
        return _validate_weekday(v) if v is not None else None


class PublicDoctorOut(BaseModel):
    id: str
    name: str
    pmdc_number: str
    specialty: str
    title: str
    qualification: str
    experience_years: int
    rating: float
    review_count: int
    city: str
    base_fee_pkr: int
    availability_label: str
    photo_url: str | None = None
    verification_status: str
    accepting_bookings: bool
    clinics: list[HospitalClinicOut]