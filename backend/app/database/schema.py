"""Domain schema v1. Versioned vector spaces are isolated by model_version_id."""
import json
import os

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint as Check, Column, DateTime, Enum, Float,
    ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint as Unique, Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.types import UserDefinedType

from app.core import env, now, uid


class Base(DeclarativeBase):
    pass


def pk():
    return Column(Uuid(as_uuid=False), primary_key=True, default=uid)


def ref(target, optional=False, unique=False):
    return Column(Uuid(as_uuid=False), ForeignKey(target, ondelete="RESTRICT"),
                  nullable=optional, unique=unique, index=True)


def string(n=None, optional=False, **kwargs):
    return Column(String(n) if n else Text, nullable=optional, **kwargs)


def choice(values, default=None):
    return Column(Enum(*values.split(), native_enum=False, create_constraint=True,
                       validate_strings=True), nullable=False, default=default)


def stamp(optional=False, **kwargs):
    return Column(DateTime(timezone=True), nullable=optional, **kwargs)


def flag(default=False):
    return Column(Boolean, nullable=False, default=default)


class Created:
    created_at = stamp(default=now)


class Timed(Created):
    updated_at = stamp(default=now, onupdate=now)


class User(Base, Timed):
    __tablename__ = "users"
    user_id = pk()
    full_name = string(150)
    email = string(255, unique=True)
    phone_number = string(32)
    google_subject = string(255, True, unique=True)
    role = choice("USER AUTHORITY ADMIN")
    email_verified = flag()
    phone_verified = flag()
    is_active = flag(True)
    mfa_enabled = flag()
    token_version = Column(Integer, nullable=False, default=0)
    last_login_at = stamp(True)


class Officer(Base, Timed):
    __tablename__ = "authority_profiles"
    authority_id = pk()
    user_id = ref("users.user_id", unique=True)
    organization_name = string(150)
    organization_type = string(100)
    officer_designation = string(100)
    official_id = string(100)
    office_address = string()
    official_phone = string(32)
    verification_status = choice("PENDING APPROVED REJECTED SUSPENDED", "PENDING")
    verified_by = ref("users.user_id", True)
    verified_at = stamp(True)


class Case(Base):
    __tablename__ = "cases"
    case_id = pk()
    assigned_authority_id = ref("authority_profiles.authority_id", True)
    case_status = choice("PENDING_REVIEW ACTIVE UNDER_VERIFICATION VERIFIED REUNITED CLOSED MERGED", "PENDING_REVIEW")
    is_child = Column(Boolean)
    merged_into_case_id = ref("cases.case_id", True)
    missing_reported_at = stamp(True)
    opened_at = stamp(default=now)
    verified_at = stamp(True)
    reunited_at = stamp(True)
    reunited_via_findkin = flag()
    closed_at = stamp(True)
    closure_reason = string(100, True)
    retention_until = stamp(True)
    biometric_deleted_at = stamp(True)
    updated_at = stamp(default=now, onupdate=now)
    __table_args__ = (
        Check("merged_into_case_id <> case_id"),
        Check("(case_status = 'MERGED') = (merged_into_case_id IS NOT NULL)"),
        Check("NOT reunited_via_findkin OR reunited_at IS NOT NULL"),
        Index("ix_cases_status_retention", "case_status", "retention_until"),
    )


class Report(Base, Timed):
    __tablename__ = "person_reports"
    report_id = pk()
    user_id = ref("users.user_id")
    case_id = ref("cases.case_id", True)
    report_type = choice("MISSING FOUND")
    full_name = string(150, True)
    gender = choice("MALE FEMALE UNKNOWN")
    age_at_event = Column(Integer)
    is_child = Column(Boolean)
    event_datetime = stamp(True)
    event_time_precision = choice("EXACT DATE_ONLY APPROXIMATE UNKNOWN")
    event_location = string(optional=True)
    clothing_description = string(optional=True)
    distinguishing_marks = string(optional=True)
    relationship = string(100, True)
    additional_details = string(optional=True)
    consent_or_authorization_recorded_at = stamp(True)
    report_status = choice("PENDING_REVIEW ACTIVE UNDER_VERIFICATION LINKED CLOSED WITHDRAWN", "PENDING_REVIEW")
    processing_status = choice("QUEUED PROCESSING COMPLETED FAILED", "QUEUED")
    processing_attempts = Column(Integer, default=0, nullable=False)
    processing_lease_until = stamp(True)
    processing_error_code = string(60, True)
    idempotency_key = string(128, True)
    request_digest = string(64, True)
    manual_intake = flag()
    matching_consent = flag()
    staff_only_fields = string(512,True)
    finder_update = string(optional=True)
    photo_review = string(32,True)
    review_revision = Column(Uuid(as_uuid=False))
    research_signal = string(32,True)
    signal_version_id = ref("model_versions.model_version_id",True)
    __table_args__ = (
        Unique("user_id", "idempotency_key"),
        Check("age_at_event BETWEEN 0 AND 125"),
        Index("ix_owner_status", "user_id", "report_status"),
        Index("ix_queue", "processing_status", "processing_lease_until", "created_at"),
    )


class Photo(Base):
    __tablename__ = "person_images"
    image_id = pk()
    report_id = ref("person_reports.report_id")
    uploader_id = ref("users.user_id",True)
    storage_key = string(optional=True)
    thumbnail_storage_key = string(optional=True)
    source_storage_key = string(optional=True)
    file_hash = string(64)
    pixel_digest = string(64, True)
    original_size_bytes = Column(BigInteger, nullable=False)
    compressed_size_bytes = Column(BigInteger, nullable=False)
    width = Column(Integer, nullable=False)
    height = Column(Integer, nullable=False)
    mime_type = string(50)
    image_format = string(20)
    quality_score = Column(Float)
    face_detected = flag()
    subject_unsure = Column(Boolean)
    validation_status = choice("PENDING VALID REJECTED")
    source_retention_until = stamp(True)
    uploaded_at = stamp(default=now)
    deleted_at = stamp(True)
    __table_args__ = (
        Unique("report_id", "file_hash"), Check("width > 0 AND height > 0"),
        Index("ix_photo_uploader_hash", "uploader_id", "file_hash"),
        Index("ix_photo_uploader_pixels", "uploader_id", "pixel_digest"),
    )


class Model(Base, Created):
    __tablename__ = "model_versions"
    model_version_id = pk()
    model_name = string(150)
    version = string(40)
    weights_path = string()
    weights_checksum = string(64)
    preprocessing_config = Column(JSON().with_variant(JSONB, "postgresql"), nullable=False)
    embedding_dimension = Column(Integer, nullable=False)
    similarity_threshold = Column(Float)
    parameter_count = Column(BigInteger)
    validation_status = choice("UNVALIDATED VALIDATED REJECTED", "UNVALIDATED")
    is_active = flag()
    activated_at = stamp(True)
    __table_args__ = (
        Unique("model_name", "version"), Check("embedding_dimension > 0"),
        Check("similarity_threshold BETWEEN -1 AND 1"),
        Check("NOT is_active OR (validation_status='VALIDATED' AND similarity_threshold IS NOT NULL AND parameter_count IS NOT NULL AND parameter_count BETWEEN 1 AND 25000000)"),
        Index("one_active_model", is_active, unique=True, sqlite_where=is_active, postgresql_where=is_active),
    )


class Vector(UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **kw):
        return "vector"

    def bind_processor(self, dialect):
        return lambda v: json.dumps(v, allow_nan=False)

    def result_processor(self, dialect, coltype):
        return lambda v: json.loads(v) if isinstance(v, str) else v


portable = env == "test" and os.getenv("TEST_JSON_VECTORS") == "1"
deferred = not portable and os.getenv("FINDKIN_VECTOR_BACKEND") == "disabled"


class Embedding(Base, Created):
    __tablename__ = "face_embeddings"
    embedding_id = pk()
    image_id = ref("person_images.image_id")
    model_version_id = ref("model_versions.model_version_id")
    alignment_digest = string(64, True)
    embedding = Column(Text() if deferred else JSON() if portable else JSON().with_variant(Vector(), "postgresql"), nullable=False)
    __table_args__ = (Unique("image_id", "model_version_id"),)


class Pair(Base, Timed):
    __tablename__ = "matches"
    match_id = pk()
    query_report_id = ref("person_reports.report_id")
    matched_report_id = ref("person_reports.report_id")
    model_version_id = ref("model_versions.model_version_id", True)
    similarity_score = Column(Float)
    threshold_used = Column(Float)
    candidate_rank = Column(Integer)
    match_type = choice("RECOVERY DUPLICATE")
    match_status = choice("PENDING VERIFIED REJECTED INSUFFICIENT_EVIDENCE SUPERSEDED", "PENDING")
    provider = choice("manual fixture authorized_test operational")
    pair_key = string(120, unique=True)
    __table_args__ = (
        Check("query_report_id < matched_report_id"),
        Check("similarity_score BETWEEN -1 AND 1"),
        Check("threshold_used BETWEEN -1 AND 1"),
        Check("candidate_rank BETWEEN 1 AND 10"),
    )


class Decision(Base):
    __tablename__ = "verifications"
    verification_id = pk()
    # Opaque historical references survive removal of a proposal or officer.
    match_id = Column(Uuid(as_uuid=False), index=True)
    case_id = ref("cases.case_id")
    authority_id = Column(Uuid(as_uuid=False), nullable=False, index=True)
    decision = choice("VERIFIED REJECTED INSUFFICIENT_EVIDENCE REQUEST_MORE_EVIDENCE SAFE_REUNIFICATION_CONFIRMED OTHER_CLOSURE")
    verification_notes = string(optional=True)
    verified_at = stamp(default=now)
    action_key = string(128, unique=True)
    request_digest = string(64)


class Notice(Base, Created):
    __tablename__ = "notifications"
    notification_id = pk()
    user_id = ref("users.user_id")
    case_id = ref("cases.case_id", True)
    report_id = ref("person_reports.report_id", True)
    notification_type = choice("REPORT_RECEIVED AUTHORITY_NEW_REPORT AUTHORITY_REVIEW_REQUIRED FOLLOW_UP_REQUIRED CONTACT_REQUEST CASE_UPDATE SYSTEM_ALERT")
    title = string(200)
    message = string()
    is_read = flag()
    delivery_status = choice("PENDING SENT FAILED", "SENT")
    dedupe_key = string(128, True, unique=True)
    read_at = stamp(True)


class ErasureJob(Base, Created):
    """Committed before removing any private file. Cleared only after all removals succeed."""
    __tablename__ = "account_file_cleanup"
    user_id = Column(Uuid(as_uuid=False), primary_key=True)
    object_keys = Column(JSON, nullable=False)


class Audit(Base, Created):
    __tablename__ = "audit_logs"
    log_id = pk()
    user_id = Column(Uuid(as_uuid=False), index=True)
    action = string(150)
    resource_type = string(50)
    resource_id = Column(Uuid(as_uuid=False))
    action_status = string(30, default="OK")
    reason_code = string(100, True)
    request_id = Column(Uuid(as_uuid=False))
    __table_args__ = (Index("ix_log_date", "created_at"),)
