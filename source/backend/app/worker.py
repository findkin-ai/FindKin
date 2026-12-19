import os
import time
import secrets
from datetime import timedelta
from sqlalchemy import delete, or_, select

from app import core, images, metrics, photo_review
from app.core import now, Problem
from app.database import Session, audit, notify, serialize
from app.database.schema import Case, Embedding, Photo, Report
from app.matching import ELIGIBLE, compose
from app.reports import admins


def claim():
    with Session.begin() as db:
        serialize(db)
        r = db.scalar(select(Report).join(Case).where(
            Case.case_status.in_(ELIGIBLE),
            or_(Report.processing_status == "QUEUED",
                (Report.processing_status == "PROCESSING") & (Report.processing_lease_until < now())))
            .order_by(Report.created_at).limit(1).with_for_update(skip_locked=True))
        if r:
            r.processing_status = "PROCESSING"
            r.processing_attempts += 1
            r.processing_lease_until = now() + timedelta(minutes=5)
            return r.report_id, r.processing_attempts


def failure(db, report, error):
    if report.photo_review and report.photo_review != photo_review.CORRECTION:
        report.photo_review,report.review_revision = photo_review.PENDING,core.uid()
        report.signal_version_id = report.research_signal = None
        photo_review.invalidate_pairs(db,report)
    report.processing_status = "FAILED"
    report.processing_error_code = error.code if isinstance(error, Problem) else "PROCESSING_UNAVAILABLE"
    report.processing_lease_until = None
    key = f"failure:{report.report_id}:{report.processing_attempts}"
    case = db.get(Case, report.case_id)
    admins(db, "SYSTEM_ALERT", "Processing issue", "Manual review or retry needed.", key)
    from app.coordination import broadcast
    if not (core.mode=="operational" and report.matching_consent):
        broadcast(db,case.case_id,"SYSTEM_ALERT","Manual review needed",
              "Processing needs attention.",key,report.report_id)
    if getattr(error, "image_id", None):
        photo = db.get(Photo, error.image_id)
        if photo and photo.report_id == report.report_id:
            photo.validation_status = "REJECTED"
            if report.photo_review:
                report.photo_review=photo_review.CORRECTION
            if photo.uploader_id==report.user_id:
                notify(db, report.user_id, "FOLLOW_UP_REQUIRED", "Your photo needs attention",
                       "Open your report and check the marked photo. Contact staff if replacement is unsafe.",
                       "image:" + photo.image_id, report=report.report_id)
    print("Review processing failed:", report.processing_error_code, flush=True)
    audit(db, None, "PROCESSING_FAILED", "report", report.report_id, report.processing_error_code, "FAILED")


def run_one(provider):
    from app.matching import process
    job = claim()
    if not job:
        return False
    rid, attempt = job
    start, failed = time.perf_counter(), False
    try:
        with Session.begin() as db:
            serialize(db)
            report = db.get(Report, rid)
            # A confirmed account removal may have retired this job after claim().
            if report is not None and report.processing_status == "PROCESSING" and report.processing_attempts == attempt:
                process(db, report, provider)
    except Exception as exc:
        failed = True
        with Session.begin() as db:
            serialize(db)
            r = db.get(Report, rid)
            if r is not None and r.processing_status == "PROCESSING" and r.processing_attempts == attempt:
                failure(db, r, exc)
    metrics.record("worker", start, failed)
    return True


def purge_photo(db, p, store, source_only=False):
    names = ["source_storage_key"] if source_only else ["source_storage_key", "thumbnail_storage_key", "storage_key"]
    for attr in names:
        key = getattr(p, attr)
        if key:
            shared = db.scalar(select(Photo.image_id).where(Photo.image_id != p.image_id,
                or_(Photo.storage_key == key, Photo.source_storage_key == key, Photo.thumbnail_storage_key == key)))
            if not shared:
                store.delete(key)
            setattr(p, attr, None)
    if not source_only:
        db.execute(delete(Embedding).where(Embedding.image_id == p.image_id))
        p.deleted_at = now()
        p.file_hash = secrets.token_hex(32)
        p.pixel_digest = None
        p.quality_score = None


def cleanup(store=None):
    from app.account_cleanup import retry
    retry()
    store = store or images.objects
    with Session.begin() as db:
        serialize(db)
        for p in db.scalars(select(Photo).where(Photo.source_storage_key.is_not(None),
                                                Photo.source_retention_until <= now()).limit(25)):
            purge_photo(db, p, store, True)
        for p in db.scalars(select(Photo).where(Photo.deleted_at.is_not(None), Photo.storage_key.is_not(None)).limit(25)):
            purge_photo(db, p, store)
        case = db.scalar(select(Case).where(Case.case_status.in_(["REUNITED", "CLOSED"]),
            Case.biometric_deleted_at.is_(None), Case.retention_until <= now())
            .order_by(Case.retention_until).with_for_update().limit(1))
        if not case:
            return
        for r in db.scalars(select(Report).filter_by(case_id=case.case_id)):
            for p in db.scalars(select(Photo).filter_by(report_id=r.report_id)):
                purge_photo(db, p, store)
            r.full_name = r.age_at_event = r.event_location = r.relationship = None
            r.clothing_description = r.distinguishing_marks = r.additional_details = None
            r.gender, r.event_datetime, r.event_time_precision = "UNKNOWN", None, "UNKNOWN"
            r.request_digest = None
            r.research_signal = r.signal_version_id = r.review_revision = r.photo_review = None
        case.biometric_deleted_at = now()
        audit(db, None, "BIOMETRIC_CLEANUP", "case", case.case_id)


def serve():
    provider = compose()
    last = 0
    token = os.getenv("FINDKIN_INSTANCE")
    signal = core.root.parent / "stop"
    while True:
        try:
            if token and signal.is_file() and signal.read_text(encoding="ascii") == token:
                return
            if time.monotonic() - last > 10:
                last = time.monotonic()
                images.expire_uploads()
                try:
                    cleanup()
                except Exception:
                    with Session.begin() as db:
                        audit(db, None, "CLEANUP_RETRY", "case", status="FAILED")
                        admins(db, "SYSTEM_ALERT", "Cleanup delayed", "Check private storage and worker health.",
                               "cleanup:" + str(int(time.time()) // 3600))
            processed = run_one(provider)
            (core.root / "pulse").touch()
            if not processed:
                time.sleep(1)
        except Exception:
            print("Worker unavailable. Retrying.", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    serve()
