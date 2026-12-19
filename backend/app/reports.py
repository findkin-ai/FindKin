from datetime import datetime
import hashlib
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import select, func
from starlette.concurrency import run_in_threadpool

from app import matching, callbacks, coordination as team, core, images, photo_review, finder_updates, finder_support
from app.access import action_key, team_case, open_case, staff_access
from app.auth import DB, Input, Owner, PrivateWriter, SignedIn, PUBLIC, rate
from app.core import exists, valid, require, now
from app.event_dates import EARLIEST, ZONE, EventDate
from app.database import audit, notify, serialize
from app.database.schema import Case, Notice, Officer, Photo, Report, User

router = APIRouter()
Key = Annotated[str, Depends(action_key)]
Page = Annotated[int, Query(ge=0, le=100000)]
RECEIPT = "Your report was saved privately. FindKin does not send emergency services."


@router.get("/reports/date-limits")
def date_limits(user: Owner, db: DB):
    from app.model_control import permits
    return {"photo_search":core.mode=="operational" and permits(db), "zone": ZONE.key, "earliest": EARLIEST.isoformat(), "now": now().isoformat()}


@router.post("/reports/validate-date")
def validate_date(body: EventDate, user: Owner, kind: Literal["FOUND", "MISSING"] | None = None):
    # Older clients sent no kind. New callers always specify the current form.
    body.check(kind or "MISSING")
    return {"ok": True}


class Fields(EventDate):
    full_name: str | None = Field(None, max_length=150)
    gender: Literal["MALE", "FEMALE", "UNKNOWN"] = "UNKNOWN"
    age_at_event: int | None = Field(None, ge=0, le=125)
    is_child: bool | None = None
    event_location: str | None = Field(None, max_length=400)
    clothing_description: str | None = Field(None, max_length=600)
    distinguishing_marks: str | None = Field(None, max_length=600)
    relationship: str | None = Field(None, max_length=100)
    additional_details: str | None = Field(None, max_length=1500)


class Submission(Fields):
    consent: StrictBool
    manual_intake: StrictBool = False
    matching_consent: StrictBool = False
    photos: list[UUID] = Field(max_length=photo_review.MAX_PHOTOS_PER_REPORT)
    photo_checks: list[photo_review.SubjectCheck] = Field(default_factory=list, max_length=photo_review.MAX_PHOTOS_PER_REPORT)


class FoundInfo(Input):
    """Optional facts supplied by the Finder. Do not overwrite earlier or restricted fields."""
    full_name: str | None = Field(None, min_length=1, max_length=150)
    age_at_event: int | None = Field(None, strict=True, ge=0, le=125)
    gender: Literal["MALE", "FEMALE"] | None = None
    clothing_description: str | None = Field(None, min_length=1, max_length=600)
    distinguishing_marks: str | None = Field(None, min_length=1, max_length=600)
    additional_details: str | None = Field(None, min_length=1, max_length=1500)

    def add_to(self, report):
        hidden = set((report.staff_only_fields or "").split(","))
        for name, value in self.model_dump(exclude_none=True).items():
            if "*" in hidden or name in hidden:
                continue
            old = getattr(report, name)
            valid(old is None or (name == "gender" and old == "UNKNOWN"),
                  "Your report has changed. Check the original details before continuing.", "STALE_REVIEW")
            if name == "age_at_event" and report.is_child is not None:
                valid((value < 18) == report.is_child, "Check the age or leave it blank if you are unsure.")
            setattr(report, name, value)


class Supplement(Input):
    photos: list[UUID] = Field(min_length=1, max_length=photo_review.MAX_PHOTOS_PER_REPORT)
    photo_checks: list[photo_review.SubjectCheck] = Field(default_factory=list, max_length=photo_review.MAX_PHOTOS_PER_REPORT)
    consent: StrictBool
    details: Fields | None = None
    found_info: FoundInfo | None = None
    voluntary: StrictBool = False
    replace_image_id: UUID | None = None


class Receipt(BaseModel):
    report_id: str
    status: Literal["SUBMITTED"] = "SUBMITTED"
    message: str = RECEIPT


class Summary(BaseModel):
    report_id: str
    report_type: str
    created_at: datetime
    status: str


def summary(report):
    return Summary(report_id=report.report_id, report_type=report.report_type, created_at=report.created_at,
                   status="CLOSED" if report.report_status == "CLOSED" else "SUBMITTED")


def evidence(db, r, viewer=None):
    return [dict(image_id=p.image_id, state=p.validation_status, unsure=bool(p.subject_unsure))
            for p in photo_review.photos(db,r)
            if viewer is None or p.uploader_id == viewer.user_id]


def present(db, report, viewer=None):
    hidden = set((report.staff_only_fields or "").split(",")) if viewer else set()
    return {**summary(report).model_dump(), **{k: getattr(report,k) for k in Fields.model_fields if "*" not in hidden and k not in hidden},
            "photos": evidence(db, report, viewer) if report.report_status != "CLOSED" else []}


def admins(db, kind, title, text, key):
    for uid in db.scalars(select(User.user_id).filter_by(role="ADMIN", is_active=True)):
        notify(db, uid, kind, title, text, f"{key}:{uid}")


@router.post("/uploads")
async def upload(request: Request, user: PrivateWriter):
    require(user.role in (*PUBLIC, "AUTHORITY") and user.email_verified)
    rate(("uploads", user.user_id), 45, 600)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > core.max_bytes:
            images.reject("FILE_TOO_LARGE")
        data.extend(chunk)
    return await run_in_threadpool(images.stage, data, request.headers.get("content-type"), user.user_id)


class UploadSet(Input):
    photos: list[UUID] = Field(min_length=1, max_length=photo_review.MAX_PHOTOS_PER_REPORT)
    report_id: UUID | None = None


@router.post("/uploads/check-set")
def check_set(body: UploadSet, user: PrivateWriter, db: DB):
    require(user.role in (*PUBLIC, "AUTHORITY") and user.email_verified)
    rate(("upload-set", user.user_id), 150, 600)
    prior = []
    if body.report_id:
        report = exists(db.scalar(select(Report).filter_by(report_id=str(body.report_id), user_id=user.user_id)))
        prior = list(db.scalars(select(Photo).filter_by(report_id=report.report_id, uploader_id=user.user_id)))
    batch = images.staged_batch(user.user_id, body.photos)
    issues = images.set_issues(batch, user.user_id, prior)
    return {"issues": [{"position": pos, "code": code, "message": text}
                        for pos, (code, text) in issues.items()]}


def submit(db, user, kind, body, key):
    require(user.role in PUBLIC and kind in ("MISSING", "FOUND"))
    digest = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
    serialize(db)
    prev = db.scalar(select(Report).filter_by(user_id=user.user_id, idempotency_key=key))
    if prev:
        valid(prev.request_digest == digest, "Start a new submission for changed details.", "KEY_REUSED")
        return Receipt(report_id=prev.report_id)
    rate(("submit", user.user_id), 15, 3600)
    valid(body.consent, "Confirm your authorization to submit this information.")
    valid(body.event_location, "Please give the event location.")
    body.check(kind)
    if kind == "MISSING":
        valid(body.full_name and body.relationship, "Enter the missing person’s name and your relationship.")
    elif body.manual_intake:
        valid(body.additional_details, "Include the circumstances when submitting without a photo.")
    if body.manual_intake:
        valid(not body.photos, "Manual reporting accepts details only.")
    else:
        valid(1 <= len(body.photos) <= photo_review.MAX_PHOTOS_PER_REPORT, "Provide 1 to 5 clear, distinct photos.")
    photo_review.check_answers(body.photos, body.photo_checks, kind=="MISSING" and not body.manual_intake)
    from app.model_control import permits
    valid(not body.matching_consent or (not body.manual_intake and core.mode=="operational" and permits(db)),
          "Automatic comparison is unavailable. Choose manual review or try again later.")
    case = Case()
    db.add(case)
    db.flush()
    r = Report(**body.model_dump(exclude={"photos", "consent", "photo_checks"}), case_id=case.case_id,
               user_id=user.user_id, report_type=kind, consent_or_authorization_recorded_at=now(),
               idempotency_key=key, request_digest=digest)
    db.add(r)
    db.flush()
    attached = images.attach(db, r.report_id, user.user_id, body.photos)
    photo_review.mark_unsure(db, user, body.photo_checks, attached)
    photo_review.changed(db,r,user)
    notify(db, user.user_id, "REPORT_RECEIVED", "Report received", RECEIPT, "received:" + r.report_id, report=r.report_id)
    title = finder_support.URGENT_TITLE if kind == "FOUND" and finder_support.needs_priority(db, r.case_id) else "New report"
    if not matching.automatic(r):
        team.broadcast(db, r.case_id, "AUTHORITY_NEW_REPORT", title,
                   "A new report is ready for review.", r.report_id, r.report_id)
    if not matching.automatic(r) and not db.scalar(team.verified().limit(1)):
        callbacks.alert_admins(db, r.report_id)
    if title==finder_support.URGENT_TITLE and not matching.automatic(r):
        admins(db, "AUTHORITY_NEW_REPORT", title, "An urgent report is in the shared queue.", r.report_id)
    audit(db, user, "SUBMIT_" + kind, "report", r.report_id)
    return Receipt(report_id=r.report_id)


@router.post("/reports/missing", status_code=202)
def missing(body: Submission, user: Owner, db: DB, key: Key) -> Receipt:
    return submit(db, user, "MISSING", body, key)


@router.post("/reports/found", status_code=202)
def found(body: Submission, user: Owner, db: DB, key: Key) -> Receipt:
    return submit(db, user, "FOUND", body, key)


@router.get("/reports/me")
def own(user: Owner, db: DB, page: Page = 0) -> list[Summary]:
    rows = list(db.scalars(select(Report).filter_by(user_id=user.user_id)
            .order_by(Report.created_at.desc()).limit(25).offset(page*25)))
    if core.mode!="operational" or not rows:
        return [summary(r) for r in rows]
    matched = set(db.scalars(select(Report.report_id).where(Report.user_id==user.user_id,
        Report.report_id.in_([r.report_id for r in rows]), Report.report_id.in_(matching.linked_reports(db)))))
    result = []
    for r in rows:
        item = summary(r)
        if matching.automatic(r) and r.report_status not in ("CLOSED","WITHDRAWN"):
            if r.report_id in matched or r.report_status=="LINKED":
                item.status = "POSSIBLE_MATCH"
            elif r.processing_status=="FAILED" or r.photo_review==photo_review.CORRECTION:
                item.status = "UNAVAILABLE"
            elif r.processing_status!="COMPLETED":
                item.status = "CHECKING"
            else:
                step = finder_updates.current(db,r)
                item.status = step["action"] if step else "SAVED"
        result.append(item)
    return result


@router.get("/reports/me/verified-matches")
def verified_matches(user: Owner, db: DB, since: Annotated[str | None, Query(pattern="^[a-f0-9]{64}$")] = None):
    return finder_updates.dashboard(db, user, since)


@router.post("/reports/{rid}/request-contact")
def request_contact(rid: UUID, body: finder_updates.ContactRequest, user: Owner, db: DB):
    serialize(db)
    report = exists(db.scalar(select(Report).filter_by(user_id=user.user_id, report_id=str(rid))))
    return finder_updates.request_contact(db, user, report, body)


@router.get("/reports/me/{rid}")
def detail(rid: UUID, user: Owner, db: DB):
    report = exists(db.scalar(select(Report).filter_by(user_id=user.user_id, report_id=str(rid))))
    result = present(db, report,user)
    if report.report_status != "CLOSED":
        result["response"] = callbacks.owner_state(db, report)
        result["support_status"],result["authorities"] = finder_support.support(db,report)
        result["update"] = finder_updates.owner_status(db, report, user)
        if report.report_type == "MISSING":
            result["can_add_photos"] = bool(db.scalar(select(Notice.notification_id).filter_by(
                user_id=user.user_id, report_id=report.report_id, notification_type="FOLLOW_UP_REQUIRED")))
        if any(p["state"]=="REJECTED" for p in result["photos"]):
            result["guidance"] = "Please upload photographs of the same individual. Replace the marked photo if safe."
        elif report.report_type=="MISSING" and not report.manual_intake and not matching.automatic(report):
            result["guidance"] = ("The Authority reviewed this photo set. This step does not confirm identity."
                                  if photo_review.cleared(report) else
                                  "Your submission requires additional verification. An authorized officer reviews the photographs.")
    return result


@router.post("/reports/{rid}/continue-review")
def continue_review(rid: UUID, user: Owner, db: DB):
    serialize(db)
    report = exists(db.scalar(select(Report).filter_by(user_id=user.user_id, report_id=str(rid))))
    update = finder_updates.current(db, report)
    valid(update and update["action"] == finder_updates.AUTO, "Refresh the report to see the current step.")
    report.finder_update = None
    audit(db, user, "FINDER_CONTINUE_REVIEW", "report", report.report_id)
    return {"ok": True}


@router.post("/reports/{rid}/evidence", status_code=202)
def supplement(rid: UUID, body: Supplement, user: SignedIn, db: DB) -> Receipt:
    serialize(db)
    valid(body.consent, "Confirm authorization.")
    require(user.email_verified)
    report = exists(db.get(Report, str(rid)))
    staff = user.role == "AUTHORITY"
    if staff:
        case = team_case(db, user, report.case_id, True)
    else:
        require(report.user_id == user.user_id)
        case = db.get(Case, report.case_id)
    open_case(case)
    require(team.can_acknowledge(db, report), "EVIDENCE_CLOSED", "This report is no longer accepting evidence.")
    previous = evidence(db, report)
    replacement = body.replace_image_id
    if body.found_info is not None or body.voluntary:
        require(not staff and not replacement and report.report_type == "FOUND")
    if replacement:
        photo = exists(db.scalar(select(Photo).filter_by(report_id=report.report_id, image_id=str(replacement),
                                                       deleted_at=None, validation_status="REJECTED")))
        require(staff or photo.uploader_id==user.user_id)
        valid(len(body.photos) == 1, "Replace just the affected photo.")
        photo.deleted_at = now()
    else:
        valid(not any(p["state"]=="REJECTED" for p in previous),
              "Replace the marked photograph first.")
        if not staff:
            if report.report_type == "FOUND":
                update = finder_updates.current(db,report)
                if body.voluntary:
                    require(finder_updates.voluntary_completion(db,report,update))
                else:
                    require(update and update["action"] in ("MORE_PHOTOS", finder_updates.AUTO))
                if body.voluntary or update["action"] == finder_updates.AUTO:
                    valid(finder_updates.COMPLETE_MIN <= len(body.photos) <= finder_updates.COMPLETE_MAX,
                          "Choose 1 to 4 additional authorized photos.")
                if body.found_info is not None:
                    body.found_info.add_to(report)
            else:
                require(db.scalar(select(Notice).filter_by(
                    user_id=user.user_id, report_id=report.report_id, notification_type="FOLLOW_UP_REQUIRED")))
        cap = photo_review.photo_limit(report)
        valid(len(previous) + len(body.photos) <= cap, f"A report can have at most {cap} photos.")
    if body.details:
        require(staff and report.report_type == "FOUND")
        if body.details.event_datetime is not None:
            body.details.check(report.report_type)
        restricted=set((report.staff_only_fields or "").split(",")) - {""}
        for k, v in body.details.model_dump(exclude_none=True).items():
            if k in {"event_datetime", "event_time_precision"} and body.details.event_datetime is None:
                continue
            if getattr(report, k) is None or getattr(report, k) == "UNKNOWN":
                setattr(report, k, v)
                restricted.add(k)
        report.staff_only_fields = ",".join(sorted(restricted))
    photo_review.check_answers(body.photos, body.photo_checks, not staff)
    attached = images.attach(db, report.report_id, user.user_id, body.photos)
    photo_review.mark_unsure(db, user, body.photo_checks, attached)
    report.processing_status, report.processing_attempts = "QUEUED", 0
    report.processing_error_code = report.processing_lease_until = None
    finder_updates.clear(list(db.scalars(select(Report).filter_by(case_id=case.case_id))))
    report.manual_intake = False
    photo_review.changed(db,report,user)
    if not matching.automatic(report):
        team.broadcast(db,case.case_id,"AUTHORITY_REVIEW_REQUIRED","Evidence updated",
                   "Review the updated report.",core.uid(),report.report_id)
    audit(db, user, "ADD_EVIDENCE", "report", report.report_id,
          "VOLUNTARY_COMPLETION" if body.voluntary else None)
    return Receipt(report_id=report.report_id)


@router.get("/media/{image_id}")
def media(image_id: UUID, user: SignedIn, db: DB, thumb: bool = False, x_purpose: str = Header("")):
    photo = exists(db.get(Photo, str(image_id)))
    r = db.get(Report, photo.report_id)
    case = db.get(Case, r.case_id)
    require(user.email_verified and not photo.deleted_at)
    if user.role in PUBLIC:
        require(r.user_id == user.user_id and photo.uploader_id == user.user_id)
    else:
        staff_access(db, user, case, x_purpose or None)
    require(case.case_status not in ("CLOSED", "REUNITED", "MERGED"))
    audit(db, user, "VIEW_MEDIA", "image", photo.image_id, x_purpose if user.role == "ADMIN" else None)
    return Response(images.objects.read(photo.thumbnail_storage_key if thumb else photo.storage_key), media_type="image/webp")


@router.get("/notifications/me")
def inbox(user: SignedIn, db: DB, page: Page = 0):
    stmt = select(Notice).filter_by(user_id=user.user_id)
    if core.mode=="operational" and user.role=="AUTHORITY":
        # Also remove stale intake alerts from earlier installations.
        stmt = stmt.where(Notice.case_id.is_(None) |
            (Notice.case_id.in_(matching.matched_cases(db, sources=True)) & (Notice.title=="Possible match")) |
            (Notice.case_id.in_(team.support_cases()) &
             ((Notice.notification_type=="CONTACT_REQUEST") |
              (Notice.report_id.in_(select(Report.report_id).where(
                  Report.manual_intake.is_(True) | Report.matching_consent.is_not(True)))))))
    elif core.mode=="operational" and user.role in PUBLIC:
        stmt = stmt.where((Notice.title!="Similar photo found") |
            Notice.report_id.in_(matching.linked_reports(db)) |
            Notice.report_id.in_(select(Report.report_id).where(Report.report_status=="LINKED")))
    rows = db.scalars(stmt.order_by(Notice.created_at.desc()).limit(25).offset(page*25))
    result = []
    for n in rows:
        item = dict(notification_id=n.notification_id, title=n.title, message=n.message,
                    is_read=n.is_read, created_at=n.created_at, report_id=n.report_id)
        if n.case_id and user.role=="AUTHORITY":
            case = db.get(Case,n.case_id)
            if case and case.case_status in ("ACTIVE","VERIFIED","PENDING_REVIEW","UNDER_VERIFICATION"):
                item["case_id"] = case.case_id
            item["report_id"] = None
        result.append(item)
    return result


@router.patch("/notifications/{nid}/read")
def read(nid: UUID, user: SignedIn, db: DB):
    n = exists(db.scalar(select(Notice).filter_by(notification_id=str(nid), user_id=user.user_id)))
    n.is_read, n.read_at = True, now()
    return {"ok": True}


@router.post("/reports/{rid}/retention-request")
def retention(rid: UUID, user: Owner, db: DB):
    serialize(db)
    r = exists(db.scalar(select(Report).filter_by(report_id=str(rid), user_id=user.user_id)))
    finder_updates.clear(list(db.scalars(select(Report).filter_by(case_id=r.case_id))))
    r.matching_consent = False
    photo_review.invalidate_pairs(db, r)
    from sqlalchemy import delete
    from app.database.schema import Embedding
    db.execute(delete(Embedding).where(Embedding.image_id.in_(
        select(Photo.image_id).where(Photo.report_id==r.report_id))))
    admins(db, "CONTACT_REQUEST", "Retention request", "An owner requested withdrawal review.", "retain:" + r.report_id)
    audit(db, user, "RETENTION_REQUEST", "report", r.report_id)
    return {"message": "Your request has been recorded for staff review."}


@router.get("/public/statistics")
def statistics(db: DB):
    base = select(func.count()).select_from(Case).where(
        Case.is_child.is_(True), Case.missing_reported_at.is_not(None),
        Case.case_status.notin_(["MERGED", "PENDING_REVIEW"]))
    return {"children_reported_missing": db.scalar(base), "children_reunited_via_findkin":
            db.scalar(base.where(Case.reunited_at.is_not(None), Case.reunited_via_findkin.is_(True)))}
