"""One local network. Participation records acknowledgement, never ownership."""
from hashlib import sha256
import re
from sqlalchemy import select
from app import core
from app.auth import officer
from app.database import audit, notify
from app.database.schema import Audit, Case, Officer, Report, User


def verified():
    return (select(Officer).join(User, User.user_id == Officer.user_id)
            .where(Officer.verification_status == "APPROVED", User.role == "AUTHORITY",
                   User.is_active.is_(True), User.phone_verified.is_(True), User.email_verified.is_(True),
                   User.mfa_enabled.is_(True), User.mfa_secret_encrypted.is_not(None)))


def team_case(db, user, cid, lock=False):
    # Obtain fresh authorization after the writer lock, including session revocation.
    profile = db.scalar(verified().where(User.user_id==user.user_id, User.token_version==user.token_version))
    core.require(profile)
    query = select(Case).where(Case.case_id==str(cid), visible_to(profile, db))
    return core.exists(db.scalar(query.with_for_update() if lock else query))


def support_cases():
    # Manual submissions and explicit requests for help have a separate inbox.
    requested = select(Audit.resource_id).where(Audit.action=="OWNER_CALLBACK", Audit.resource_type=="report")
    withdrawn = select(Audit.resource_id).where(Audit.action=="RETENTION_REQUEST", Audit.resource_type=="report",
                                                Audit.resource_id.is_not(None))
    return select(Report.case_id).where(
        Report.report_status.notin_(("CLOSED","WITHDRAWN")), Report.report_id.notin_(withdrawn),
        Report.manual_intake.is_(True) | Report.matching_consent.is_not(True) | Report.report_id.in_(requested)
    ).correlate(None)


def visible_to(profile, db):
    # Sharing applies to open work. Previously unrelated staff cannot read archived notes.
    from app.matching import ELIGIBLE
    involved = select(Audit.log_id).where(Audit.user_id==profile.user_id,
        Audit.resource_type=="case", Audit.resource_id==Case.case_id,
        Audit.action.in_(("VIEW_CASE","CLASSIFY","CLOSE","CASE_ACCEPTED","VERIFIED",
                          "SAFE_REUNIFICATION_CONFIRMED"))).exists()
    if core.mode=="operational":
        from app.matching import matched_cases
        return ((Case.case_status.in_(ELIGIBLE) &
                 (Case.case_id.in_(matched_cases(db)) | Case.case_id.in_(support_cases()) |
                  (Case.case_status=="VERIFIED"))) | (Case.case_status.notin_(ELIGIBLE) & involved))
    return (Case.case_status.in_(ELIGIBLE) | (Case.assigned_authority_id==profile.authority_id) | involved)


def broadcast(db, case_id, kind, title, message, event, report=None):
    for member in db.scalars(verified()):
        key = sha256(f"{event}:{member.authority_id}".encode()).hexdigest()
        notify(db, member.user_id, kind, title, message, "team:"+key, case_id, report)


def organization(profile):
    # Only a reviewed organization label may cross the staff boundary.
    text = " ".join(profile.organization_name.split())
    if (not text or len(text)>150 or re.search(r"[@:/]|www[.]|(?:\d\D*){5}|[.][a-z]{2,}\b",text,re.I)
            or not all(c.isalnum() or c in " &.,()-'" for c in text)):
        return "Verified Authority"
    return text


def stamp(profile, report):
    approved = core.utc_instant(profile.verified_at).isoformat() if profile.verified_at else None
    return sha256(f"{profile.authority_id}|{approved}|{report.report_id}|{report.review_revision}".encode()).hexdigest()


def revision(rows):
    return sha256(repr(sorted((r.report_id,r.review_revision,r.report_status) for r in rows)).encode()).hexdigest()


def handlers(db, rows):
    """Resolve audit acknowledgements against current approval and evidence revision."""
    result = {r.report_id:{} for r in rows}
    if not result:
        return result
    by_id = {r.report_id:r for r in rows}
    query = verified().add_columns(Audit.resource_id, Audit.reason_code).join(Audit, Audit.user_id==Officer.user_id).where(
        Audit.action=="REPORT_ACK", Audit.resource_type=="report", Audit.resource_id.in_(result),
        Audit.action_status=="OK").order_by(Audit.created_at, Audit.log_id)
    for person, rid, key in db.execute(query):
        if key==stamp(person,by_id[rid]):
            result[rid][person.authority_id] = organization(person)
    return result


def can_acknowledge(db, report):
    return report.report_status not in ("CLOSED","WITHDRAWN") and not db.scalar(
        select(Audit.log_id).filter_by(action="RETENTION_REQUEST",resource_type="report",resource_id=report.report_id))


def acknowledge(db, user, report):
    profile = officer(db,user)
    key = stamp(profile,report)
    if profile.authority_id in handlers(db,[report])[report.report_id]:
        return False
    audit(db,user,"REPORT_ACK","report",report.report_id,key)
    notify(db, report.user_id, "CASE_UPDATE", "Report acknowledged",
           f"{organization(profile)} is reviewing your report. This does not confirm emergency dispatch.",
           "handling:"+key, report=report.report_id)
    return True


def contact_history(db, rows):
    query = select(Audit, Officer).join(Officer, Officer.user_id==Audit.user_id).where(
        Audit.action=="CONTACT", Audit.resource_type=="report", Audit.resource_id.in_([r.report_id for r in rows])
    ).order_by(Audit.created_at.desc()).limit(25)
    return [dict(organization=organization(o), report_id=a.resource_id, outcome=a.reason_code, recorded_at=a.created_at)
            for a,o in db.execute(query)]
