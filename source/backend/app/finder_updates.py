"""Scoped evidence completion and independently approved communication to each report owner."""
import json
import re
from hashlib import sha256
from typing import Literal
from uuid import UUID

from cryptography.fernet import InvalidToken
from fastapi import APIRouter
from pydantic import Field, StrictBool, StrictInt, field_validator, model_validator
from sqlalchemy import select

from app import core, photo_review, matching
from app.access import team_case, open_case, reports
from app.auth import Authority, DB, Input, officer as acting_officer, vault
from app.core import exists, require, valid
from app.database import audit, notify, serialize
from app.database.schema import Audit, Case, Decision, Notice, Officer, Pair, Report, User
from app.event_dates import ZONE

router = APIRouter(prefix="/authority")
AUTO = "COMPLETE_PHOTOS"
# The first photo counts toward the report limit.
COMPLETE_MIN, COMPLETE_MAX = 1, photo_review.MAX_PHOTOS_PER_REPORT - 1
SHARING = ("SHARE_VERIFIED", "SHARE_CHILD_SUMMARY")
PENDING = "Review pending."
NO_MATCH = "The Authority has not confirmed a match after review. This does not rule out a future match."


# Never copy the original location, contacts or case narrative to a release.
# The text checks supplement independent officer review of every field.
RESTRICTED = re.compile(
    r"\b(?:house|apartment|apt|flat|unit|plot|residence|residential|address|street|lane|"
    r"road|avenue|building|floor|gali|makan|makaan|ghar|phone|mobile|whatsapp|email|"
    r"gmail|tel|www|https?|facebook|instagram|telegram|zero|one|two|three|four|five|six|"
    r"seven|eight|nine)\b|[a-z]\.[a-z]{2,}\b|\bdot\s+(?:com|net|org|pk)\b", re.I)


def safe_text(value):
    return (any(c.isalpha() for c in value) and all(c.isalpha() or c in " '-,." for c in value)
            and not RESTRICTED.search(value))


class PublicSummary(Input):
    # A redacted name remains available when the full name is not cleared.
    display_name: str | None = Field(None, min_length=1, max_length=50)
    age_at_event: StrictInt | None = Field(None, ge=0, le=125)
    area: str = Field(min_length=2, max_length=60)
    clothing: str = Field(min_length=2, max_length=120)
    details: str = Field(min_length=2, max_length=180)
    full_name: str | None = Field(None, min_length=1, max_length=150)
    gender: Literal["MALE", "FEMALE"] | None = None
    missing_when: str | None = Field(None, min_length=8, max_length=90)
    found_when: str | None = Field(None, min_length=8, max_length=90)
    distinguishing_marks: str | None = Field(None, min_length=2, max_length=120)

    @field_validator("display_name", "full_name", "area", "clothing", "details", "distinguishing_marks")
    @classmethod
    def plain_text(cls, value):
        if value is not None and not safe_text(value):
            raise ValueError("Remove addresses, numbers, links and contact information.")
        return value

    @model_validator(mode="after")
    def approved_name(self):
        if bool(self.full_name) == bool(self.display_name):
            raise ValueError("Approve a full name or an alternative display name.")
        return self


def share_options(source_report):
    """Offer only specific report facts for explicit, per-recipient approval by the reviewing officer."""
    options = {}
    hidden = set((source_report.staff_only_fields or "").split(","))
    if "*" in hidden:
        return options
    if "full_name" not in hidden and source_report.full_name and safe_text(source_report.full_name):
        options["full_name"] = source_report.full_name
    if "gender" not in hidden and source_report.gender in ("MALE", "FEMALE"):
        options["gender"] = source_report.gender
    if "age_at_event" not in hidden and source_report.age_at_event is not None:
        options["age_at_event"] = source_report.age_at_event
    precision = source_report.event_time_precision
    if (source_report.event_datetime and precision in ("EXACT","DATE_ONLY","APPROXIMATE")
            and not {"event_datetime", "event_time_precision"} & hidden):
        stamp = core.utc_instant(source_report.event_datetime)
        if precision == "EXACT":
            local = stamp.astimezone(ZONE)
            when = local.strftime("%d %b %Y, %H:%M") + " (" + ZONE.key + ")"
        else:
            when = ("Around " if precision == "APPROXIMATE" else "") + stamp.strftime("%d %b %Y")
        options["missing_when" if source_report.report_type == "MISSING" else "found_when"] = when
    return options


def agrees(summary, source_report):
    facts = share_options(source_report)
    for field in ("full_name", "gender", "missing_when", "found_when", "age_at_event"):
        supplied = getattr(summary, field)
        if supplied is None or (field == "age_at_event" and source_report.age_at_event is None):
            continue
        if facts.get(field) != supplied:
            return False
    return True


class Release(Input):
    """One approved recipient on the exact recovery link being verified."""
    report_id: UUID
    revision: UUID | None
    summary: PublicSummary
    authorized: StrictBool
    safeguarding_confirmed: StrictBool = False


class Update(Input):
    action: Literal["NO_CONFIRMED_MATCH", "MORE_PHOTOS", "SHARE_VERIFIED", "SHARE_CHILD_SUMMARY", "REVOKE"]
    revision: UUID | None
    reviewed: StrictBool
    authorized: StrictBool = False
    safeguarding_confirmed: StrictBool = False
    summary: PublicSummary | None = None


def adults_only(case, rows):
    return case.is_child is False and all(
        r.is_child is not True and (r.age_at_event is None or r.age_at_event >= 18) for r in rows)


def verified_source(db, case, report, rows):
    """Resolve the opposite report on this specific independently verified recovery link."""
    if case.case_status != "VERIFIED" or report.report_status != "LINKED":
        return None
    targets = {r.report_id:r for r in rows if r.report_type != report.report_type and r.report_status == "LINKED"}
    links = db.scalars(select(Pair).join(Decision, Pair.match_id == Decision.match_id).where(
        Decision.case_id == case.case_id, Decision.decision == "VERIFIED",
        Pair.match_type == "RECOVERY", Pair.match_status == "VERIFIED",
        Pair.provider.in_(("manual","authorized_test","operational")),
        ((Pair.query_report_id == report.report_id) & Pair.matched_report_id.in_(list(targets))) |
        ((Pair.matched_report_id == report.report_id) & Pair.query_report_id.in_(list(targets)))))
    sources = {p.matched_report_id if p.query_report_id == report.report_id else p.query_report_id for p in links}
    return targets[sources.pop()] if len(sources) == 1 else None


def no_pending_link(db, report):
    return not db.scalar(select(Pair.match_id).where(
        Pair.match_status.in_(("PENDING","INSUFFICIENT_EVIDENCE","VERIFIED")),
        matching.pair_filter([report.report_id])))


def eligible(db, case, report, action, source=None):
    if (core.env=="production" or core.mode=="operational") and action in SHARING:
        return False
    rows = reports(db, case)
    if not all(photo_review.cleared(r) for r in rows):
        return False
    if db.scalar(select(Audit.log_id).where(Audit.action == "RETENTION_REQUEST",
                  Audit.resource_id.in_([r.report_id for r in rows]))):
        return False
    if action in SHARING:
        classified = case.is_child is True if action == "SHARE_CHILD_SUMMARY" else adults_only(case, rows)
        source_report = verified_source(db, case, report, rows) if classified else None
        if source_report and source is not None:
            source.append(source_report)
        return source_report is not None
    if report.report_type != "FOUND" or report.processing_status != "COMPLETED" or not no_pending_link(db, report):
        return False
    if action == AUTO:
        if db.scalar(select(Audit.log_id).where(Audit.resource_id == report.report_id,
                Audit.resource_type == "report", Audit.action.in_(("FINDER_CONTINUE_REVIEW","FINDER_REVOKE")))):
            return False
        items = photo_review.photos(db, report)
        return bool(case.case_status in ("PENDING_REVIEW","ACTIVE","UNDER_VERIFICATION")
                    and report.report_type == "FOUND" and not report.manual_intake and report.review_revision
                    and not report.processing_error_code and report.consent_or_authorization_recorded_at
                    and len(items)==1 and items[0].uploader_id == report.user_id
                    and items[0].validation_status == "VALID" and (core.mode=="operational" or not items[0].subject_unsure))
    if case.case_status not in ("ACTIVE","UNDER_VERIFICATION"):
        return False
    if action == "MORE_PHOTOS":
        items = photo_review.photos(db, report)
        return adults_only(case, rows) and len(items)<photo_review.photo_limit(report) and all(
            p.uploader_id == report.user_id and p.validation_status == "VALID" for p in items)
    return action == "NO_CONFIRMED_MATCH"


def choices(db, case, report):
    actions = ["REVOKE"] if report.finder_update else []
    options = SHARING if case.case_status == "VERIFIED" else ("NO_CONFIRMED_MATCH","MORE_PHOTOS")
    return actions + [a for a in options if eligible(db, case, report, a)]


def clear(rows):
    for r in rows:
        r.finder_update = None


def store_update(report, **fields):
    data = dict(case=report.case_id, report=report.report_id, owner=report.user_id,
                revision=report.review_revision, **fields)
    report.finder_update = vault.encrypt(json.dumps(data).encode()).decode()


def completion_stored(report):
    if not report.finder_update:
        return False
    try:
        return json.loads(vault.decrypt(report.finder_update.encode())).get("action") == AUTO
    except (InvalidToken, ValueError, AttributeError):
        return False


def offer_completion(db, report, scan):
    """Only a completed photo search can open this step. Do not replace an officer update."""
    case = db.get(Case, report.case_id)
    if ((report.finder_update and not completion_stored(report)) or not eligible(db, case, report, AUTO)
            or not matching.followup_allowed(db, report, scan.version, scan.scope)):
        return
    store_update(report, action=AUTO, version=scan.version, scope=scan.scope)
    audit(db, None, "FINDER_COMPLETION_AVAILABLE", "report", report.report_id)
    notify(db, report.user_id, "CASE_UPDATE", "Found report updated",
           "Open your found report to review the next step.", core.uid(), report=report.report_id)


def current(db, report):
    """Recheck scope and revocation at each owner read and follow-up submission."""
    if not report.finder_update or report.report_status in ("CLOSED", "WITHDRAWN"):
        return None
    try:
        data = json.loads(vault.decrypt(report.finder_update.encode()))
    except (InvalidToken, ValueError):
        return None
    case = db.get(Case, report.case_id)
    if (data["report"] != report.report_id or data["revision"] != report.review_revision
            or data["owner"] != report.user_id or data["case"] != report.case_id):
        return None
    if data["action"] == AUTO:
        if eligible(db, case, report, AUTO) and matching.followup_allowed(db, report, data["version"], data["scope"]):
            return data
        return None
    if data["action"] in SHARING and data.get("safeguarding_confirmed") is not True:
        return None
    officer = db.get(Officer, data["officer"])
    account = db.get(User, officer.user_id) if officer else None
    source = []
    if (not account or not account.is_active or account.role != "AUTHORITY"
            or not account.email_verified or not account.phone_verified or officer.verification_status != "APPROVED"
            or not account.mfa_enabled or not account.mfa_secret_encrypted
            or not eligible(db, case, report, data["action"], source)):
        return None
    if data["action"] in SHARING:
        source_report = source[0]
        if "source" in data and data["source"] != [source_report.report_id, source_report.review_revision]:
            return None
        try:
            summary = PublicSummary.model_validate(data.get("summary"))
        except ValueError:
            return None
        if not agrees(summary, source_report):
            return None
        data["summary"] = summary.model_dump(exclude_none=True)
    return data


def release_reference(report):
    return sha256(report.finder_update.encode()).hexdigest()


def callback_key(report):
    return "finder-contact:" + release_reference(report)


def contact_requested(db, report):
    return bool(db.scalar(select(Notice.notification_id).filter_by(dedupe_key=callback_key(report))))


def approved_view(db, user, report, data, requested=None):
    require(report.user_id == user.user_id and data["action"] in SHARING)
    audit(db, user, "READ_APPROVED_SUMMARY", "report", report.report_id)
    return {"status":"VERIFIED", "report_type":report.report_type, "summary":data["summary"], "release_ref":release_reference(report),
            "contact_requested":contact_requested(db, report) if requested is None else requested,
            "message":"An officer verified the match and approved these details for you."}


def dashboard(db, user, since):
    # Look up only this owner's linked reports. The ordinary list API stays free of identity fields.
    records = db.scalars(select(Report).where(Report.user_id == user.user_id,
        Report.report_status == "LINKED", Report.finder_update.is_not(None))
        .order_by(Report.created_at.desc(), Report.report_id))
    approved = []
    digest = sha256(user.user_id.encode())
    for report in records:
        data = current(db, report)
        if data and data["action"] in SHARING:
            requested = contact_requested(db, report)
            digest.update((release_reference(report) + str(requested)).encode())
            approved.append((report, data, requested))
    version = digest.hexdigest()
    # Always recheck live authorization. Unchanged polls need no personal data or new read audit.
    if since == version:
        return {"version":version}
    return {"version":version, "matches":[
        {"report_id":r.report_id, **approved_view(db, user, r, data, requested)}
        for r, data, requested in approved]}


class ContactRequest(Input):
    release_ref: str = Field(pattern="^[a-f0-9]{64}$")


def request_contact(db, user, report, body):
    data = current(db, report)
    valid(data and data["action"] in SHARING and report.user_id == user.user_id
          and release_reference(report) == body.release_ref,
          "These details are no longer current. Check your dashboard again.", "RELEASE_UNAVAILABLE")
    if not contact_requested(db, report):
        officer = db.get(Officer, data["officer"])
        who = "Finder" if report.report_type=="FOUND" else "Reporter"
        notify(db, officer.user_id, "CONTACT_REQUEST", who + " requested contact",
               f"Open the case and contact the {who} using the account contact details.",
               callback_key(report), case=report.case_id, report=report.report_id)
        audit(db, user, who.upper()+"_REQUEST_CONTACT", "report", report.report_id)
    return {"contact_requested":True}


def voluntary_completion(db, report, data):
    """Allow a single owner-initiated addition, independent of any search result."""
    if report.report_type != "FOUND" or report.report_status not in ("PENDING_REVIEW", "ACTIVE"):
        return False
    if report.finder_update:
        if not data or data["action"] != "NO_CONFIRMED_MATCH":
            return False
    elif core.mode != "manual" and not (core.mode=="operational" and not report.matching_consent):
        return False
    case = db.get(Case, report.case_id)
    # Reuse all evidence, retention, consent, withdrawal and link guards.
    return case.case_status in ("PENDING_REVIEW", "ACTIVE") and eligible(db, case, report, AUTO)


def pending_status(db, report):
    status = report.processing_status
    if db.scalar(select(Audit.log_id).filter_by(action="RETENTION_REQUEST",resource_id=report.report_id)):
        state = "WITHDRAWAL"
        message = "Automatic comparisons have stopped. Staff will review your withdrawal request."
    elif report.manual_intake:
        state = "DETAILS_ONLY"
        message = "No automatic face search was performed because no photo was submitted. An officer must review the details manually."
    elif status == "FAILED":
        state = "UNAVAILABLE"
        message = "The photo search could not be completed. An officer needs to review this report manually."
    elif core.mode=="operational" and not report.matching_consent:
        state = "MANUAL"
        message = "This report is for manual review. No automatic comparison is running."
    elif status in ("QUEUED", "PROCESSING") and core.mode in matching.AUTOMATIC:
        state = "CHECKING"
        message = "Your report is being processed. This page will update automatically."
    elif core.mode == "manual":
        state = "MANUAL"
        message = ("No automatic face search was performed. An officer must check this report manually. "
                   "There is no verified result yet.")
    elif core.mode=="operational" and report.report_type=="MISSING":
        state = "REVIEW"
        message = "An officer will check the report. New found reports can be compared while your case is open."
    else:
        # Do not infer a completed scan or expose a pending proposal from worker completion.
        state = "REVIEW"
        message = "No verified result is available. An officer must review the report."
    result = {"status":"PENDING", "stage":state, "message":PENDING + " " + message}
    if matching.automatic(report):
        result["message"] = {"CHECKING":"Checking your photos...", "UNAVAILABLE":"Search unavailable. Check your photos.",
                             "WITHDRAWAL":"Automatic search stopped."}.get(state, "Check your photos.")
    if state == "CHECKING":
        result["checking"] = True
    return result


def owner_status(db, report, user):
    require(report.user_id == user.user_id)
    automatic = matching.automatic(report) and report.report_status not in ("CLOSED","WITHDRAWN")
    if automatic and (report.report_status=="LINKED" or db.scalar(matching.active_links(db).where(
            matching.pair_filter([report.report_id])).limit(1))):
        return {"status":"POSSIBLE_MATCH", "message":matching.SIMILAR}
    data = current(db, report)
    if automatic and not data and report.processing_status=="COMPLETED" and report.photo_review!=photo_review.CORRECTION:
        return {"status":"SAVED", "message":"No match yet. We'll check new reports automatically."}
    if not data:
        result = pending_status(db, report)
        if voluntary_completion(db, report, data):
            result.update(optional_photos=True, minimum=COMPLETE_MIN, maximum=COMPLETE_MAX)
        return result
    action = data["action"]
    if action == AUTO:
        if core.mode=="operational":
            return {"status":AUTO, "minimum":COMPLETE_MIN, "maximum":COMPLETE_MAX,
                    "message":"No match yet. Your report is saved. Additional photos are optional."}
        return {"status":AUTO, "minimum":COMPLETE_MIN, "maximum":COMPLETE_MAX,
                "message":"The photo search found no match in the records it could check. "
                          "This does not rule out a match. Your original report is saved. "
                          "You can add photos or continue with human review."}
    if action in SHARING:
        return approved_view(db, user, report, data)
    result = {"status":action, "message":NO_MATCH}
    if action == "NO_CONFIRMED_MATCH" and voluntary_completion(db, report, data):
        result.update(optional_photos=True, minimum=COMPLETE_MIN, maximum=COMPLETE_MAX)
    if action == "MORE_PHOTOS":
        n = len(photo_review.photos(db,report))
        result.update(minimum=1, maximum=photo_review.photo_limit(report)-n)
        result["message"] += (f" If safe and authorized, you may add up to {result['maximum']} more {'photo' if result['maximum']==1 else 'photos'}" 
                              " of the same person to this report. Contact the Authority if this is unsafe.")
    return result


@router.post("/cases/{cid}/reports/{rid}/owner-update")
@router.post("/cases/{cid}/reports/{rid}/finder-update")
def publish(cid: UUID, rid: UUID, body: Update, user: Authority, db: DB):
    serialize(db)
    case = team_case(db, user, cid, True)
    open_case(case)
    report = exists(db.scalar(select(Report).filter_by(case_id=case.case_id, report_id=str(rid))))
    return apply_update(db, user, case, report, body)


def apply_update(db, user, case, report, body):
    """Both callers hold the case lock. The review and notice commit together."""
    valid(report.case_id == case.case_id and (report.report_type=="FOUND" or body.action in (*SHARING,"REVOKE")), "Check the intended recipient.")
    valid(body.reviewed and report.review_revision == (str(body.revision) if body.revision else None),
          "Reopen the current evidence and confirm your review.", "STALE_REVIEW")
    valid((body.action in SHARING) == bool(body.summary), "Use a summary only for a verified release.")
    if body.action in SHARING:
        valid(body.safeguarding_confirmed, "Confirm safeguarding clearance and recipient-specific permission.")
    if body.action == "SHARE_CHILD_SUMMARY":
        valid(body.summary.age_at_event is None or body.summary.age_at_event < 18, "Check the approved age at the event.")
    elif body.action == "SHARE_VERIFIED":
        valid(body.summary.age_at_event is None or body.summary.age_at_event >= 18, "Check the approved age at the event.")
    if body.action == "REVOKE":
        report.finder_update = None
    else:
        if body.action in SHARING or body.action == "MORE_PHOTOS":
            valid(body.authorized, "Confirm permission and safe handling first.")
        source = []
        valid(eligible(db,case,report,body.action,source), "Complete the independent review and verify eligibility before sending this update.")
        binding = {}
        if body.action in SHARING:
            source_report = source[0]
            valid(agrees(body.summary, source_report), "Reopen the verified report and approve the current information.")
            binding["source"] = [source_report.report_id, source_report.review_revision]
        store_update(report, officer=acting_officer(db,user).authority_id, action=body.action, **binding,
                     safeguarding_confirmed=body.safeguarding_confirmed,
                     summary=body.summary.model_dump(exclude_none=True) if body.summary else None)
    kind = "Found" if report.report_type=="FOUND" else "Missing"
    audit(db, user, ("FINDER_" if kind=="Found" else "REPORTER_")+body.action, "report", report.report_id)
    notify(db, report.user_id, "CASE_UPDATE", kind+" report updated",
           "Open your "+kind.lower()+" report for the latest guidance from the Authority.", core.uid(), report=report.report_id)
    return {"ok":True}


def revoke_officer(db, profile):
    """Suspension must not silently restore previously shared details on reapproval."""
    for report in db.scalars(select(Report).where(Report.finder_update.is_not(None))):
        try:
            source = json.loads(vault.decrypt(report.finder_update.encode())).get("officer")
        except (InvalidToken, ValueError, AttributeError):
            source = profile.authority_id
        if source == profile.authority_id:
            report.finder_update = None
            audit(db,None,"OFFICER_RELEASE_WITHDRAWN","report",report.report_id)
