"""Human review of a specific evidence revision. No inference or automatic identity decisions."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import StrictBool
from sqlalchemy import select, or_

from app import core
from app.access import team_case, open_case
from app.auth import Authority, DB, Input
from app.core import valid, exists
from app.database import audit, notify, serialize
from app.database.schema import Photo, Report, Pair

router = APIRouter(prefix="/authority")
PENDING = "PENDING"
CORRECTION = "CORRECTION_REQUIRED"
REVIEWED = "REVIEWED"
FOLLOWUP = "Please upload photographs of the same individual. Replace the marked photo on your report if safe."


class SubjectCheck(Input):
    upload_id: UUID
    answer: Literal["SAME", "DIFFERENT", "UNSURE"]


MAX_PHOTOS_PER_REPORT = 5


def photo_limit(report):
    # The initial Finder photo is included in this cap.
    return MAX_PHOTOS_PER_REPORT


def check_answers(ids, checks, required):
    if not required and not checks:
        return
    valid(len(ids) == len(checks) and [c.upload_id for c in checks] == ids,
          "Check each photo again after adding or replacing it.", "PHOTO_CHECK_REQUIRED")
    for position, check in enumerate(checks, 1):
        valid(check.answer != "DIFFERENT",
              f"Photo {position} was marked as a different person. Replace or remove it before submitting.",
              "DIFFERENT_PERSON")


def mark_unsure(db, actor, checks, attached):
    for check, photo in zip(checks, attached):
        if check.answer == "UNSURE":
            photo.subject_unsure = True
            audit(db, actor, "PHOTO_UNSURE", "image", photo.image_id)


def photos(db, report):
    return list(db.scalars(select(Photo).filter_by(report_id=report.report_id,deleted_at=None)
                           .order_by(Photo.uploaded_at,Photo.image_id)))


def cleared(report):
    return report.photo_review == REVIEWED or (
        report.photo_review is None and (report.manual_intake or report.report_type=="FOUND"))


def require_reviewed(rows):
    valid(all(cleared(r) for r in rows),
          "Review each set of photographs or request a correction before continuing.", "PHOTO_REVIEW_REQUIRED")


def invalidate_pairs(db, report):
    rid = report.report_id
    for pair in db.scalars(select(Pair).where(
            or_(Pair.query_report_id==rid,Pair.matched_report_id==rid),
            Pair.match_status.in_(("PENDING","INSUFFICIENT_EVIDENCE")))):
        pair.match_status="SUPERSEDED"


def changed(db, report, actor):
    items = photos(db,report)
    invalidate_pairs(db,report)
    report.review_revision = core.uid()
    report.signal_version_id = report.research_signal = None
    report.photo_review = PENDING if len(items)>1 else None
    if report.photo_review:
        audit(db,actor,"PHOTO_SET_PENDING","report",report.report_id)


def research_observation(db,report,signal,version):
    # A research result never changes the human review state.
    if report.research_signal != signal or report.signal_version_id != version:
        if signal!="COHESIVE" and report.photo_review==REVIEWED:
            report.photo_review,report.review_revision = PENDING,core.uid()
            invalidate_pairs(db,report)
        report.research_signal,report.signal_version_id = signal,version
        audit(db,None,"STUDY_SET_ASSESSED","report",report.report_id,signal)


class PhotoDecision(Input):
    action: Literal["REVIEWED","REQUEST_REPLACEMENT","NEEDS_REVIEW"]
    revision: UUID | None
    image_ids: list[UUID]
    image_id: UUID | None = None
    checked: StrictBool


@router.post("/cases/{cid}/reports/{rid}/photo-review")
def decide(cid: UUID,rid: UUID,body: PhotoDecision,user: Authority,db: DB):
    serialize(db)
    case = team_case(db,user,cid,True)
    open_case(case)
    r = exists(db.scalar(select(Report).filter_by(case_id=case.case_id,report_id=str(rid))))
    items = photos(db,r)
    ids = {p.image_id for p in items}
    valid(body.checked and len(items)>1 and r.photo_review in (PENDING,REVIEWED),
          "A review of the current photographs is required.")
    valid(r.review_revision == (str(body.revision) if body.revision else None)
          and len(body.image_ids)==len(ids) and {str(i) for i in body.image_ids}==ids,
          "Photographs or review changed. Reopen the report.", "STALE_PHOTO_SET")
    valid((body.action=="REQUEST_REPLACEMENT")==bool(body.image_id),"Select only the photo to replace.")
    # A positive set review does not change the underlying operational evidence.
    if body.action == "REQUEST_REPLACEMENT" or core.mode != "operational":
        r.review_revision = core.uid()
    if body.action=="REQUEST_REPLACEMENT":
        selected = exists(next((p for p in items if p.image_id==str(body.image_id)),None))
        selected.validation_status = "REJECTED"
        r.photo_review = CORRECTION
        r.signal_version_id = r.research_signal = None
        if selected.uploader_id == r.user_id:
            notify(db,r.user_id,"FOLLOW_UP_REQUIRED","Photo replacement requested",FOLLOWUP,
                   r.review_revision,report=r.report_id)
        audit(db,user,"REQUEST_REPLACEMENT","image",selected.image_id)
    elif body.action=="REVIEWED":
        valid(r.photo_review==PENDING,"This photo set has already been reviewed.")
        valid(all(p.validation_status=="VALID" for p in items),
              "Replace the marked photograph before completing review.")
        r.photo_review = REVIEWED
        if core.mode=="authorized_test" and r.research_signal=="COHESIVE":
            r.processing_status,r.processing_error_code,r.processing_lease_until = "QUEUED",None,None
    else:
        r.photo_review = PENDING
    if r.photo_review!=REVIEWED and (core.mode!="operational" or body.action=="REQUEST_REPLACEMENT"):
        invalidate_pairs(db,r)
    audit(db,user,"PHOTO_SET_"+r.photo_review,"report",r.report_id)
    return {"photo_review":r.photo_review}
