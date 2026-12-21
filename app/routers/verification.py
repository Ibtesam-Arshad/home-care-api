import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_admin, require_doctor
from app.core.storage import delete_document, read_document, save_document
from app.models.models import (
    DoctorProfile,
    DocumentType,
    User,
    UserRole,
    VerificationDocument,
    VerificationStatus,
)
from app.routers.auth import serialize_doctor
from app.schemas.verification import (
    AdminRejectVerificationRequest,
    AdminVerificationItemOut,
    RegistrationFeePaymentRequest,
    RegistrationFeePaymentResponse,
    VerificationDocumentOut,
    VerificationStatusOut,
)

doctor_verification_router = APIRouter(
    prefix="/verification",
    tags=["Doctor Verification"],
)
admin_verification_router = APIRouter(
    prefix="/admin/verifications",
    tags=["Admin Verification Gate"],
)

MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB
EXTENSION_MIME_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}
ALLOWED_EXTENSIONS = set(EXTENSION_MIME_TYPES.keys())
ALLOWED_PAYMENT_METHODS = {
    "Debit / Credit Card",
    "JazzCash",
    "Easypaisa",
    "Bank Transfer",
}
REQUIRED_DOC_TYPES = (
    DocumentType.PMDC_LICENSE.value,
    DocumentType.CNIC_FRONT.value,
    DocumentType.CNIC_BACK.value,
)
VALID_DOC_TYPES = {dt.value for dt in DocumentType}


def _resolve_mime_type(ext: str, uploaded_content_type: str | None) -> str:
    if uploaded_content_type and uploaded_content_type != "application/octet-stream":
        return uploaded_content_type
    return EXTENSION_MIME_TYPES.get(ext, "application/octet-stream")


def _serialize_doc(doc: VerificationDocument) -> VerificationDocumentOut:
    return VerificationDocumentOut(
        id=doc.id,
        doc_type=doc.doc_type,
        file_name=doc.file_name,
        mime_type=doc.mime_type,
        file_size_bytes=doc.file_size_bytes,
        uploaded_at=doc.uploaded_at,
    )


def _build_status_out(profile: DoctorProfile) -> VerificationStatusOut:
    uploaded_types = {doc.doc_type for doc in profile.documents}
    missing = [dt for dt in REQUIRED_DOC_TYPES if dt not in uploaded_types]

    return VerificationStatusOut(
        doctor_id=profile.id,
        doctor_name=profile.user.full_name,
        pmdc_number=profile.pmdc_number,
        specialty=profile.specialty,
        verification_status=profile.verification_status,
        rejection_reason=profile.rejection_reason,
        registration_fee_paid=profile.registration_fee_paid,
        registration_fee_refunded=profile.registration_fee_refunded,
        accepting_bookings=profile.accepting_bookings,
        required_docs_ready=len(missing) == 0,
        missing_required_docs=missing,
        documents=[_serialize_doc(d) for d in profile.documents],
    )


# ---- Doctor Verification Endpoints ----

@doctor_verification_router.get("/status", response_model=VerificationStatusOut)
def get_my_verification_status(
    profile: DoctorProfile = Depends(require_doctor),
) -> VerificationStatusOut:
    return _build_status_out(profile)


@doctor_verification_router.post(
    "/documents",
    response_model=VerificationDocumentOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_verification_document(
    doc_type: str = Form(
        ...,
        description="One of: pmdc_license, cnic_front, cnic_back, degree_certificate",
    ),
    file: UploadFile = File(...),
    profile: DoctorProfile = Depends(require_doctor),
    db: Session = Depends(get_db),
) -> VerificationDocumentOut:
    cleaned_type = doc_type.strip().lower()
    if cleaned_type not in VALID_DOC_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid doc_type. Must be one of: {', '.join(sorted(VALID_DOC_TYPES))}.",
        )

    original_name = Path(file.filename or "document.pdf").name
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail="Only PDF, JPG, JPEG, or PNG files are allowed.",
        )

    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=422, detail="Uploaded file is empty.")
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(
            status_code=413,
            detail="File exceeds the 5 MB size limit.",
        )

    mime_type = _resolve_mime_type(ext, file.content_type)
    stored_name = f"{cleaned_type}_{uuid.uuid4().hex[:10]}{ext}"
    stored_path = save_document(
        doctor_id=profile.id,
        stored_name=stored_name,
        content=content,
        content_type=mime_type,
    )

    # Replace existing document of the same type if already uploaded
    existing = db.execute(
        select(VerificationDocument).where(
            VerificationDocument.doctor_id == profile.id,
            VerificationDocument.doc_type == cleaned_type,
        )
    ).scalar_one_or_none()

    if existing is not None:
        delete_document(existing.file_path)
        existing.file_name = original_name
        existing.file_path = stored_path
        existing.mime_type = mime_type
        existing.file_size_bytes = len(content)
        doc_record = existing
    else:
        doc_record = VerificationDocument(
            doctor_id=profile.id,
            doc_type=cleaned_type,
            file_name=original_name,
            file_path=stored_path,
            mime_type=mime_type,
            file_size_bytes=len(content),
        )
        db.add(doc_record)

    # If the doctor was previously rejected and is resubmitting, move back to pending_review
    if profile.verification_status == VerificationStatus.REJECTED.value:
        profile.verification_status = VerificationStatus.PENDING_REVIEW.value
        profile.rejection_reason = None

    db.commit()
    db.refresh(doc_record)
    return _serialize_doc(doc_record)


@doctor_verification_router.delete("/documents/{doc_id}")
def delete_verification_document(
    doc_id: str,
    profile: DoctorProfile = Depends(require_doctor),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    doc = db.execute(
        select(VerificationDocument).where(
            VerificationDocument.id == doc_id,
            VerificationDocument.doctor_id == profile.id,
        )
    ).scalar_one_or_none()

    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    delete_document(doc.file_path)
    db.delete(doc)
    db.commit()
    return {"message": "Document removed.", "id": doc_id}


@doctor_verification_router.get("/documents/{doc_id}/file")
def download_verification_document(
    doc_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    doc = db.get(VerificationDocument, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    is_admin = user.role == UserRole.ADMIN.value
    is_owner = (
        user.role == UserRole.DOCTOR.value
        and user.doctor_profile is not None
        and user.doctor_profile.id == doc.doctor_id
    )
    if not (is_admin or is_owner):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this document.",
        )

    data = read_document(doc.file_path)
    if data is None:
        raise HTTPException(status_code=404, detail="Stored file not found on server.")

    safe_name = doc.file_name.replace('"', "").replace("\n", "").replace("\r", "")
    return Response(
        content=data,
        media_type=doc.mime_type,
        headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
    )


@doctor_verification_router.post(
    "/pay-registration-fee",
    response_model=RegistrationFeePaymentResponse,
)
def pay_doctor_registration_fee(
    payload: RegistrationFeePaymentRequest,
    profile: DoctorProfile = Depends(require_doctor),
    db: Session = Depends(get_db),
) -> RegistrationFeePaymentResponse:
    method = payload.payment_method.strip()
    if method not in ALLOWED_PAYMENT_METHODS:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported payment method. Choose from: {', '.join(sorted(ALLOWED_PAYMENT_METHODS))}.",
        )

    uploaded_types = {doc.doc_type for doc in profile.documents}
    missing = [dt for dt in REQUIRED_DOC_TYPES if dt not in uploaded_types]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Upload all required documents before paying the fee. Missing: {', '.join(missing)}.",
        )

    if (
        profile.registration_fee_paid
        and not profile.registration_fee_refunded
        and profile.verification_status != VerificationStatus.REJECTED.value
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="One-time PKR 5,000 registration fee has already been paid.",
        )

    profile.registration_fee_paid = True
    profile.registration_fee_refunded = False
    profile.verification_status = VerificationStatus.PENDING_REVIEW.value
    profile.rejection_reason = None
    profile.accepting_bookings = False

    db.commit()
    db.refresh(profile)

    return RegistrationFeePaymentResponse(
        message="PKR 5,000 registration fee received. Your PMDC verification is now pending admin review.",
        amount_pkr=5000,
        payment_method=method,
        refundable_if_rejected=True,
        verification_status=profile.verification_status,
        doctor=serialize_doctor(profile),
    )


# ---- Admin Verification Gate Endpoints ----

@admin_verification_router.get("", response_model=list[AdminVerificationItemOut])
def list_doctor_verifications(
    status_filter: str | None = None,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[AdminVerificationItemOut]:
    stmt = select(DoctorProfile).order_by(DoctorProfile.created_at.desc())
    if status_filter:
        stmt = stmt.where(DoctorProfile.verification_status == status_filter.strip().lower())

    profiles = db.execute(stmt).scalars().all()
    return [
        AdminVerificationItemOut(
            doctor_id=p.id,
            name=p.user.full_name,
            email=p.user.email,
            phone=p.user.phone,
            city=p.user.city,
            pmdc_number=p.pmdc_number,
            specialty=p.specialty,
            verification_status=p.verification_status,
            rejection_reason=p.rejection_reason,
            registration_fee_paid=p.registration_fee_paid,
            registration_fee_refunded=p.registration_fee_refunded,
            documents=[_serialize_doc(d) for d in p.documents],
        )
        for p in profiles
    ]


@admin_verification_router.post(
    "/{doctor_id}/approve",
    response_model=VerificationStatusOut,
)
def approve_doctor_verification(
    doctor_id: str,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> VerificationStatusOut:
    profile = db.get(DoctorProfile, doctor_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Doctor profile not found.")

    if not profile.registration_fee_paid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot approve doctor before the PKR 5,000 registration fee is paid.",
        )

    profile.verification_status = VerificationStatus.APPROVED.value
    profile.rejection_reason = None
    profile.registration_fee_refunded = False
    profile.accepting_bookings = True

    db.commit()
    db.refresh(profile)
    return _build_status_out(profile)


@admin_verification_router.post(
    "/{doctor_id}/reject",
    response_model=VerificationStatusOut,
)
def reject_doctor_verification(
    doctor_id: str,
    payload: AdminRejectVerificationRequest,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> VerificationStatusOut:
    profile = db.get(DoctorProfile, doctor_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Doctor profile not found.")

    profile.verification_status = VerificationStatus.REJECTED.value
    profile.rejection_reason = payload.reason.strip()
    profile.accepting_bookings = False
    if profile.registration_fee_paid:
        profile.registration_fee_refunded = True

    db.commit()
    db.refresh(profile)
    return _build_status_out(profile)