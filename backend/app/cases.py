from datetime import timedelta
import hashlib
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import Field, StrictBool
from sqlalchemy import select, or_

from app import matching, area_review, callbacks, coordination as team, core, photo_review, finder_updates, finder_support
from app.access import team_case, open_case, reports, staff_access, purpose
from app.auth import Admin, Authority, DB, Input, officer
from app.core import valid, now, exists, require
from app.database import audit, serialize, notify
from app.database.schema import Audit, Case, Decision, Model, Officer, Pair, Photo, Report, User
from app.matching import ELIGIBLE, MAX_CANDIDATES, Reference, pair_filter, pending, record, reviewable, score_rule
from app.reports import Key, Page, present, evidence

router = APIRouter()


def case_row(c):
    return dict(case_id=c.case_id, status=c.case_status, opened_at=c.opened_at,
                child=c.is_child,
                merged_into=c.merged_into_case_id, cleanup_completed=c.biometric_deleted_at)


def pending_reviews(db, rows):
    """Flag an open case only when at least one current proposal is reviewable."""
    targets = {r.report_id:r.case_id for r in rows}
    available = set()
    links = select(Pair).where(pair_filter(list(targets)),
                               Pair.match_status.in_(("PENDING","INSUFFICIENT_EVIDENCE")))
    for pair in db.scalars(links):
        keys = (pair.query_report_id,pair.matched_report_id)
        active = {targets[k] for k in keys if k in targets}
        if not active-available or not reviewable(db,pair):
            continue
        ids = {db.get(Report,k).case_id for k in keys}
        if len(ids)==2 and all(db.get(Case,k).case_status in ELIGIBLE for k in ids):
            available.update(active)
    return available


def queue(db, page, aid=None, status=None, view="matches"):
    priority = finder_support.priority_cases().label("safeguarding_priority")
    q = select(Case, priority)
    if aid:
        if core.mode=="operational":
            if view=="matches":
                q = q.where(Case.case_id.in_(matching.matched_cases(db, sources=True)))
            elif view=="verified":
                q = q.where(Case.case_status=="VERIFIED")
            else:
                q = q.where(Case.case_status.in_(matching.ELIGIBLE), Case.case_status!="VERIFIED",
                            Case.case_id.in_(team.support_cases()), ~Case.case_id.in_(matching.matched_cases(db)))
        else:
            q = q.where(team.visible_to(db.get(Officer,aid),db))
    if status:
        q = q.where(Case.case_status==status)
    page_rows = db.execute(q.order_by(Case.opened_at.desc(), Case.case_id).limit(25).offset(page*25)).all()
    grouped = {c.case_id:[] for c,_ in page_rows}
    rows = list(db.scalars(select(Report).where(Report.case_id.in_(grouped))))
    for r in rows:
        grouped[r.case_id].append(r)
    members = team.handlers(db,rows)
    blocked = set(db.scalars(select(Audit.resource_id).where(Audit.action=="RETENTION_REQUEST",
        Audit.resource_type=="report",Audit.resource_id.in_([r.report_id for r in rows]))))
    proposals = pending_reviews(db,rows) if aid else set()
    states = callbacks.callback_states(db,rows) if aid else {}
    result = []
    for c, urgent in page_rows:
        records = grouped[c.case_id]
        current = [r for r in records if r.report_status not in ("CLOSED","WITHDRAWN") and r.report_id not in blocked]
        staff = {k:v for r in current for k,v in members[r.report_id].items()}
        result.append({**case_row(c), "priority":bool(urgent), "types":sorted({r.report_type for r in records}),
                       "team":list(staff.values()),"participating":bool(aid and aid in staff),
                       "can_accept":bool(aid and any(aid not in members[r.report_id] for r in current)),
                       "review_available":c.case_id in proposals,
                       "callback_pending":c.case_status in ELIGIBLE and any(
                           states.get(r.report_id, {}).get("state")=="REQUESTED" for r in current),
                       "revision":team.revision(records),
                       "photo_review_required":any(not photo_review.cleared(r) for r in records),
                       "processing":sorted({r.processing_status for r in records})})
    return result


@router.post("/authority/cases/{cid}/accept")
def accept_case(cid: UUID, body: finder_support.Acceptance, db: DB, user: Authority):
    return finder_support.accept(db,user,cid,body)


@router.get("/authority/cases")
def workload(db: DB, user: Authority, page: Page = 0, status: str | None = None,
             view: Literal["matches","support","verified"]="matches"):
    audit(db, user, "WORKLOAD", "case")
    return queue(db, page, officer(db, user).authority_id, status, view)


def reused_photos(db, user, case, rows):
    """Staff-only identical evidence leads. They never create a biometric or identity decision."""
    if not rows or core.mode=="operational":
        return []
    withdrawn = select(Audit.log_id).where(Audit.action == "RETENTION_REQUEST",
        Audit.resource_type == "report", Audit.resource_id == Report.report_id).exists()
    base = (select(Photo.file_hash, Photo.pixel_digest).join(Report)
            .where(Photo.deleted_at.is_(None), Photo.validation_status=="VALID",
                   Report.report_status.notin_(("CLOSED","WITHDRAWN")), ~withdrawn))
    original = db.execute(base.where(Report.report_id.in_([row["report_id"] for row in rows]))).all()
    if not original:
        return []
    query = (base.with_only_columns(Report.case_id).select_from(Photo).join(Case, Report.case_id==Case.case_id)
             .where(Case.case_status.in_(ELIGIBLE), Case.case_id!=case.case_id,
                    or_(Photo.file_hash.in_([f for f,_ in original]),
                        Photo.pixel_digest.in_([d for _,d in original if d]))))
    return list(db.scalars(query.distinct().order_by(Report.case_id).limit(MAX_CANDIDATES)))


def verified_contact(db, report):
    owner = db.get(User, report.user_id)
    if owner and owner.is_active and owner.email_verified:
        return dict(name=owner.full_name, phone=owner.phone_number, email=owner.email)
    return None


def dossier(db, user, c, reason=None):
    staff_access(db, user, c, reason)
    rows, case_reports = [], []
    if c.case_status in ELIGIBLE:
        case_reports = reports(db, c)
        handling = team.handlers(db,case_reports)
        states = callbacks.callback_states(db,case_reports) if user.role=="AUTHORITY" else {}
        mine = officer(db,user).authority_id if user.role=="AUTHORITY" else None
        for r in case_reports:
            contact = verified_contact(db, r)
            source = (finder_updates.verified_source(db, c, r, case_reports)
                      if user.role == "AUTHORITY" and core.mode!="operational" else None)
            rows.append({**present(db, r), "contact": contact,
                         "share_options":finder_updates.share_options(source) if source else {}, "processing": r.processing_status,
                         "error": r.processing_error_code, "manual": r.manual_intake,
                         "photo_review":r.photo_review, "revision":r.review_revision, "photo_limit":photo_review.photo_limit(r),
                         "callback_pending":states.get(r.report_id,{}).get("state")=="REQUESTED" and team.can_acknowledge(db,r),
                         "authorities":list(handling[r.report_id].values()),
                         "can_acknowledge":team.can_acknowledge(db,r) and mine not in handling[r.report_id],
                         "acknowledged":mine in handling[r.report_id],
                         "finder_actions":finder_updates.choices(db,c,r) if user.role=="AUTHORITY" else []})
    history = db.scalars(select(Decision).filter_by(case_id=c.case_id).order_by(Decision.verified_at.desc()))
    return {**case_row(c), "reports": rows, "mode": core.mode, "revision":team.revision(case_reports),
            "same_area":area_review.same_area(db,c,case_reports) if user.role=="AUTHORITY" and core.mode!="operational" else [],
            "contacts":team.contact_history(db,case_reports),
            "reused_photos":reused_photos(db, user, c, rows), "history": [
        dict(decision=d.decision, notes=d.verification_notes, date=d.verified_at) for d in history]}


@router.post("/authority/cases/{cid}/reports/{rid}/acknowledge")
def acknowledge_report(cid: UUID, rid: UUID, body: finder_support.Acknowledge, db: DB, user: Authority):
    return finder_support.acknowledge(db, user, cid, rid, body)


@router.get("/authority/cases/{cid}")
def case_detail(cid: UUID, db: DB, user: Authority):
    return dossier(db, user, team_case(db, user, cid))


@router.get("/admin/cases/{cid}")
def oversight(cid: UUID, db: DB, user: Admin, reason: str = Depends(purpose)):
    return dossier(db, user, exists(db.get(Case, str(cid))), reason)


def related(db, c, p):
    left, right = db.get(Report, p.query_report_id), db.get(Report, p.matched_report_id)
    valid(c.case_id in (left.case_id, right.case_id), "Review unavailable.")
    return db.get(Case, right.case_id if left.case_id == c.case_id else left.case_id)


def candidates(db, user, c, reason=None):
    staff_access(db, user, c, reason)
    if c.case_status not in ELIGIBLE:
        return []
    ids = [r.report_id for r in reports(db, c)]
    seen = {c.case_id}
    rows = []
    for p in pending(db, ids):
        if core.mode=="operational" and p.provider!="operational":
            continue
        if (user.role != "AUTHORITY" and (core.env == "production" or p.provider == "operational")) or not reviewable(db, p):
            continue
        other = related(db, c, p)
        if other.case_id in seen or other.case_status not in ELIGIBLE:
            continue
        model = db.get(Model, p.model_version_id) if p.model_version_id else None
        rule = score_rule(model)
        if model and not rule:
            continue
        seen.add(other.case_id)
        recipient, options = None, {}
        if user.role == "AUTHORITY" and p.match_type == "RECOVERY" and core.mode!="operational":
            for rid in (p.query_report_id, p.matched_report_id):
                target = db.get(Report, rid)
                if target.report_type == "FOUND":
                    recipient = dict(report_id=target.report_id, revision=target.review_revision)
                elif target.report_type == "MISSING":
                    options = finder_updates.share_options(target)
        rows.append(dict(recipient=recipient, share_options=options, match_id=p.match_id, case_id=other.case_id, kind=p.match_type,
                         state=p.match_status, provider=p.provider, similarity=p.similarity_score,
                         model=model.version if model else None, threshold=p.threshold_used,
                         rank=len(rows)+1 if rule else None,
                         scoring=rule.describe() if rule else None))
        if len(rows) == MAX_CANDIDATES:
            break
    return rows


@router.get("/authority/cases/{cid}/candidates")
def reviews(cid: UUID, user: Authority, db: DB):
    return candidates(db, user, team_case(db, user, cid))


@router.get("/authority/cases/{cid}/candidates/{mid}/evidence")
def candidate_evidence(cid: UUID, mid: UUID, user: Authority, db: DB):
    """Only the two current reports on this proposal, never unrelated evidence."""
    origin = team_case(db, user, cid)
    proposal = exists(next((row for row in candidates(db, user, origin) if row["match_id"] == str(mid)), None))
    other = team_case(db, user, proposal["case_id"])
    pair = exists(db.get(Pair, str(mid)))
    ids = (pair.query_report_id, pair.matched_report_id)
    rows = list(db.scalars(select(Report).where(Report.report_id.in_(ids))))
    require(len(rows)==2 and {r.case_id for r in rows} == {origin.case_id, other.case_id}
            and all(team.can_acknowledge(db, r) and
                    (pair.provider=="operational" or photo_review.cleared(r)) for r in rows))
    target = next(r for r in rows if r.case_id == other.case_id)
    audit(db, user, "VIEW_CANDIDATE", "match", pair.match_id)
    if pair.provider=="operational":
        return dict(match_id=pair.match_id, sides=[
            dict(report_type=r.report_type, report_id=r.report_id, case_id=r.case_id,
                 location=r.event_location, contact=verified_contact(db,r), contacts=team.contact_history(db,[r]),
                 revision=r.review_revision, reviewed=photo_review.cleared(r),
                 photos=[p for p in evidence(db,r) if p["state"]=="VALID"])
            for r in sorted(rows, key=lambda r:r.report_type!="MISSING")])
    return dict(report_type=target.report_type, location=target.event_location,
                contact=verified_contact(db, target),
                photos=[p for p in evidence(db, target) if p["state"] == "VALID"])


@router.get("/admin/cases/{cid}/candidates")
def admin_reviews(cid: UUID, user: Admin, db: DB, reason: str = Depends(purpose)):
    return candidates(db, user, exists(db.get(Case, str(cid))), reason)


class Link(Input):
    other_case_id: UUID


@router.post("/authority/cases/{cid}/propose")
def propose(cid: UUID, body: Link, user: Authority, db: DB):
    serialize(db)
    valid(core.mode!="operational", "Only automatic comparisons are available.")
    first, second = [team_case(db, user, i, True) for i in (cid, body.other_case_id)]
    for case in (first, second):
        open_case(case)
        photo_review.require_reviewed(reports(db,case))
    record(db, reports(db, first)[0], Reference(reports(db, second)[0]), "manual")
    audit(db, user, "MANUAL_REVIEW", "case", first.case_id)
    return {"ok": True}


class Classification(Input):
    is_child: StrictBool | None


def reconcile(c, rows, child):
    missing = [r.created_at for r in rows if r.report_type == "MISSING"]
    c.missing_reported_at = min(missing) if missing else None
    if c.is_child != child:
        finder_updates.clear(rows)
    c.is_child = child


@router.post("/authority/cases/{cid}/activate")
def activate(cid: UUID, body: Classification, user: Authority, db: DB):
    serialize(db)
    c = team_case(db, user, cid, True)
    valid(c.case_status in ("PENDING_REVIEW", "ACTIVE", "VERIFIED"), "Cannot classify this case.")
    rows = reports(db, c)
    photo_review.require_reviewed(rows)
    if c.case_status == "PENDING_REVIEW":
        valid(all(r.processing_status in ("COMPLETED", "FAILED") for r in rows),
              "Processing in progress. Finish processing or record a manual review.")
        c.case_status = "ACTIVE"
        for r in rows:
            r.report_status = "ACTIVE"
    reconcile(c, rows, body.is_child)
    audit(db, user, "CLASSIFY", "case", c.case_id, str(body.is_child))
    return case_row(c)


class Review(Input):
    decision: Literal["VERIFIED", "REJECTED", "INSUFFICIENT_EVIDENCE", "REQUEST_MORE_EVIDENCE"]
    match_id: UUID | None = None
    notes: str = Field(min_length=10, max_length=800)
    independently_checked: StrictBool = False
    finder_release: finder_updates.Release | None = None
    is_child: StrictBool | None = None


class Reunion(Input):
    notes: str = Field(min_length=10, max_length=800)
    safety_confirmed: StrictBool
    via_findkin: StrictBool


class Closure(Input):
    notes: str = Field(min_length=10, max_length=800)
    reason: Literal["SAFE_REUNIFICATION", "WITHDRAWAL", "RESOLVED_ELSEWHERE", "INVALID_REPORT", "OTHER_DOCUMENTED"]


def begin_action(db, user, cid, key, body):
    serialize(db)
    case = team_case(db, user, cid, True)
    # Preserve the digest of earlier requests that lacked the optional release.
    omit = {"finder_release"} if isinstance(body, Review) and body.finder_release is None else set()
    if isinstance(body, Review) and body.finder_release:
        optional = ("full_name", "gender", "missing_when", "found_when", "distinguishing_marks")
        omit = {"finder_release":{"summary":{k for k in optional if getattr(body.finder_release.summary,k) is None}}}
    fingerprint = hashlib.sha256((str(cid) + user.user_id + body.model_dump_json(exclude=omit)).encode()).hexdigest()
    previous = db.scalar(select(Decision).filter_by(action_key=key))
    valid(not previous or previous.request_digest == fingerprint, "Action key reused.", "KEY_REUSED")
    return case, None if previous else fingerprint


def history(db, user, c, body, key, digest, decision, pair=None):
    db.add(Decision(case_id=c.case_id, authority_id=officer(db,user).authority_id,
                    decision=decision, action_key=key, request_digest=digest,
                    verification_notes=body.notes, match_id=pair.match_id if pair else None))
    audit(db, user, decision, "case", c.case_id)


def merge(db, user, c, other, body, p):
    valid(body.independently_checked, "Confirm independent identity and relationship checks.")
    rows = reports(db, c) + reports(db, other)
    photo_review.require_reviewed(rows)
    finder_updates.clear(rows)
    for r in rows:
        r.case_id, r.report_status = c.case_id, "LINKED"
    other.case_status, other.merged_into_case_id = "MERGED", c.case_id
    c.verified_at, c.case_status = now(), "VERIFIED"
    reconcile(c, rows, body.is_child)
    ids = [r.report_id for r in rows]
    # Verified operational cases leave the search pool. Retire every alternative
    # so unrelated one-photo reports can resume their original completion step.
    affected = pair_filter(ids) if p.provider=="operational" else (
        Pair.query_report_id.in_(ids) & Pair.matched_report_id.in_(ids))
    for redundant in db.scalars(select(Pair).where(affected,
            Pair.match_status.in_(["PENDING", "INSUFFICIENT_EVIDENCE"]))):
        if redundant.match_id != p.match_id:
            redundant.match_status = "SUPERSEDED"
    audit(db, user, "MERGE", "case", other.case_id)


@router.post("/authority/cases/{cid}/decisions")
def review(cid: UUID, body: Review, db: DB, user: Authority, key: Key):
    c, digest = begin_action(db, user, cid, key, body)
    if not digest:
        return case_row(c)
    open_case(c)
    p = None
    release = body.finder_release
    valid(not release or core.mode!="operational", "Use the private callback to coordinate contact.")
    if release:
        valid(body.decision == "VERIFIED" and body.independently_checked and body.is_child is not None,
              "Verify the link independently and confirm the age group before sharing details.")
    if body.decision == "REQUEST_MORE_EVIDENCE":
        for r in reports(db, c):
            notify(db, r.user_id, "FOLLOW_UP_REQUIRED", "Follow-up requested",
                   "Please contact the responsible authority. Only provide additional evidence if safe and authorized.",
                   f"{key}:{r.report_id}", report=r.report_id)
        if c.case_status == "ACTIVE":
            c.case_status = "UNDER_VERIFICATION"
    else:
        valid(body.match_id, "Select a proposed link.")
        p = exists(db.get(Pair, str(body.match_id)))
        valid(reviewable(db, p), "Unavailable proposal.")
        valid(p.match_status in ("PENDING", "INSUFFICIENT_EVIDENCE"), "Already reviewed.")
        if p.model_version_id:
            valid(db.get(Model, p.model_version_id).is_active, "Review version unavailable.")
        other = team_case(db, user, related(db, c, p).case_id, True)
        open_case(other)
        valid(other.case_id != c.case_id, "Already linked.")
        if body.decision == "VERIFIED":
            merge(db, user, c, other, body, p)
        else:
            for item in (c, other):
                if item.case_status == "UNDER_VERIFICATION":
                    item.case_status = "ACTIVE"
        p.match_status = body.decision
    history(db, user, c, body, key, digest, body.decision, p)
    if release:
        valid(p.match_type == "RECOVERY" and str(release.report_id) in (p.query_report_id, p.matched_report_id),
              "The recipient must own the found report on this link.")
        # Expose the decision only inside this transaction so the usual release checks
        # can verify it. Any failed check rolls back the merge, decision and notice.
        db.flush()
        recipient = exists(db.get(Report, str(release.report_id)))
        valid(recipient.report_type == "FOUND", "Choose a Finder for this update.")
        update = finder_updates.Update(
            action="SHARE_CHILD_SUMMARY" if body.is_child else "SHARE_VERIFIED",
            revision=release.revision, reviewed=body.independently_checked,
            authorized=release.authorized, safeguarding_confirmed=release.safeguarding_confirmed,
            summary=release.summary)
        finder_updates.apply_update(db, user, c, recipient, update)
    return case_row(c)


class Contact(Input):
    channel: Literal["PHONE", "EMAIL", "IN_PERSON"]
    outcome: Literal["ATTEMPTED", "REACHED", "FOLLOW_UP"]
    report_id: UUID


@router.post("/authority/cases/{cid}/contact")
def contact(cid: UUID, body: Contact, user: Authority, db: DB):
    serialize(db)
    case = team_case(db, user, cid, True)
    open_case(case)
    target = exists(db.scalar(select(Report).filter_by(case_id=case.case_id,report_id=str(body.report_id))))
    require(team.can_acknowledge(db,target))
    callbacks.contact_update(db, target, body.outcome)
    audit(db, user, "CONTACT", "report", str(body.report_id), body.channel + "_" + body.outcome)
    return {"ok": True}


def retire(db, case):
    case.retention_until = now() + timedelta(days=core.retention_days)
    ids = []
    for r in reports(db, case):
        ids.append(r.report_id)
        r.finder_update = None
        r.report_status = "CLOSED"
        r.processing_lease_until = None
        if r.processing_status in ("QUEUED", "PROCESSING"):
            r.processing_status, r.processing_error_code = "FAILED", "CASE_RETIRED"
    for p in db.scalars(select(Pair).where(pair_filter(ids))):
        if p.match_status in ("PENDING", "INSUFFICIENT_EVIDENCE"):
            p.match_status = "SUPERSEDED"
        p.similarity_score = p.candidate_rank = p.threshold_used = None


@router.post("/authority/cases/{cid}/reunification")
def reunite(cid: UUID, body: Reunion, db: DB, user: Authority, key: Key):
    c, digest = begin_action(db, user, cid, key, body)
    if digest:
        valid(c.case_status == "VERIFIED" and body.safety_confirmed, "Verify identity and confirm safe reunification first.")
        photo_review.require_reviewed(reports(db,c))
        valid(len({r.report_type for r in reports(db, c)}) == 2, "This requires both missing and found evidence.")
        c.reunited_at, c.reunited_via_findkin, c.case_status = now(), body.via_findkin, "REUNITED"
        retire(db, c)
        history(db, user, c, body, key, digest, "SAFE_REUNIFICATION_CONFIRMED")
    return case_row(c)


@router.post("/authority/cases/{cid}/close")
def close(cid: UUID, body: Closure, db: DB, user: Authority, key: Key):
    c, digest = begin_action(db, user, cid, key, body)
    if digest:
        valid(c.case_status in (*ELIGIBLE, "REUNITED"), "Case already closed.")
        valid((body.reason == "SAFE_REUNIFICATION") == (c.case_status == "REUNITED"),
              "Safe reunification requires its own prior confirmation.")
        if c.case_status != "REUNITED":
            retire(db, c)
        if body.reason == "INVALID_REPORT":
            c.missing_reported_at = None
        c.closed_at, c.case_status, c.closure_reason = now(), "CLOSED", body.reason
        history(db, user, c, body, key, digest, "OTHER_CLOSURE")
        audit(db, user, "CLOSE", "case", c.case_id, body.reason)
    return case_row(c)
