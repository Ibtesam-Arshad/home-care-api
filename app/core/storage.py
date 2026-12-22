from functools import lru_cache
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import settings

UPLOADS_ROOT = Path(__file__).resolve().parents[2] / "uploads"
S3_PREFIX = "s3://"


@lru_cache(maxsize=1)
def _get_s3_client():
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url.strip(),
        region_name=settings.s3_region.strip() or "ap-southeast-1",
        aws_access_key_id=settings.s3_access_key_id.strip(),
        aws_secret_access_key=settings.s3_secret_access_key.strip(),
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def save_document(
    doctor_id: str,
    stored_name: str,
    content: bytes,
    content_type: str,
) -> str:
    if settings.s3_enabled:
        key = f"doctors/{doctor_id}/{stored_name}"
        _get_s3_client().put_object(
            Bucket=settings.s3_bucket_name.strip(),
            Key=key,
            Body=content,
            ContentType=content_type,
        )
        return f"{S3_PREFIX}{key}"

    doctor_dir = UPLOADS_ROOT / doctor_id
    doctor_dir.mkdir(parents=True, exist_ok=True)
    stored_path = doctor_dir / stored_name
    stored_path.write_bytes(content)
    return str(stored_path)


def read_document(file_path: str) -> bytes | None:
    if file_path.startswith(S3_PREFIX):
        if not settings.s3_enabled:
            return None
        key = file_path[len(S3_PREFIX) :]
        try:
            obj = _get_s3_client().get_object(
                Bucket=settings.s3_bucket_name.strip(),
                Key=key,
            )
            return obj["Body"].read()
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"NoSuchKey", "404", "NotFound"}:
                return None
            raise

    path = Path(file_path)
    if not path.exists():
        return None
    return path.read_bytes()


def delete_document(file_path: str) -> None:
    if file_path.startswith(S3_PREFIX):
        if not settings.s3_enabled:
            return
        key = file_path[len(S3_PREFIX) :]
        try:
            _get_s3_client().delete_object(
                Bucket=settings.s3_bucket_name.strip(),
                Key=key,
            )
        except ClientError:
            pass
        return

    Path(file_path).unlink(missing_ok=True)


# ---- Profile Avatars (Patients & Doctors) ----

def _is_safe_segment(segment: str) -> bool:
    return bool(segment) and Path(segment).name == segment and ".." not in segment


def save_avatar(
    user_id: str,
    stored_name: str,
    content: bytes,
    content_type: str,
) -> str:
    if settings.s3_enabled:
        key = f"avatars/{user_id}/{stored_name}"
        _get_s3_client().put_object(
            Bucket=settings.s3_bucket_name.strip(),
            Key=key,
            Body=content,
            ContentType=content_type,
        )
        return f"{S3_PREFIX}{key}"

    avatar_dir = UPLOADS_ROOT / "avatars" / user_id
    avatar_dir.mkdir(parents=True, exist_ok=True)
    stored_path = avatar_dir / stored_name
    stored_path.write_bytes(content)
    return str(stored_path)


def read_avatar(user_id: str, stored_name: str) -> bytes | None:
    if not (_is_safe_segment(user_id) and _is_safe_segment(stored_name)):
        return None

    if settings.s3_enabled:
        return read_document(f"{S3_PREFIX}avatars/{user_id}/{stored_name}")

    path = UPLOADS_ROOT / "avatars" / user_id / stored_name
    if not path.exists():
        return None
    return path.read_bytes()


def delete_avatar(user_id: str, stored_name: str) -> None:
    if not (_is_safe_segment(user_id) and _is_safe_segment(stored_name)):
        return

    if settings.s3_enabled:
        delete_document(f"{S3_PREFIX}avatars/{user_id}/{stored_name}")
        return

    (UPLOADS_ROOT / "avatars" / user_id / stored_name).unlink(missing_ok=True)