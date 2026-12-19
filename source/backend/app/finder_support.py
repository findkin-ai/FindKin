"""Receipt and safeguarding triage independent of face search and identity review."""
from app import coordination as team
from uuid import UUID

from sqlalchemy import or_, select

from app.access import team_case, reports, open_case
from app.auth import Input
from app.core import exists, valid
from app.database import audit, serialize
from app.database.schema import Case, Report

URGENT_TITLE = "Priority safeguarding review"



def priority_cases():
    """Flag priority without overriding chronological order. This flag never classifies the person or changes a decision."""
    at_risk = or_(Report.is_child.is_(True), Report.age_at_event < 18,
                  Report.is_child.is_(None) & Report.age_at_event.is_(None))
    return (Case.case_status == "PENDING_REVIEW") & select(Report.report_id).where(
        Report.case_id == Case.case_id, Report.report_type == "FOUND",
        Report.report_status.notin_(("CLOSED", "WITHDRAWN")), at_risk).exists()


def needs_priority(db, case_id):
    return bool(db.scalar(select(Case.case_id).where(Case.case_id == case_id, priority_cases())))


class Acknowledge(Input):
    revision: UUID | None


class Acceptance(Input):
    revision: str


def support(db, report, case=None):
    case = case or db.get(Case, report.case_id)
    if case.case_status in ("CLOSED", "REUNITED", "MERGED") or not team.can_acknowledge(db,report):
        return None, []
    names = list(team.handlers(db,[report])[report.report_id].values())
    return ("ACKNOWLEDGED" if names else "RECEIVED"), names


def acknowledge(db, user, cid, rid, body):
    serialize(db)
    case = team_case(db, user, cid, True)
    open_case(case)
    report = exists(db.scalar(select(Report).filter_by(case_id=case.case_id, report_id=str(rid))))
    valid(report.review_revision == (str(body.revision) if body.revision else None),
          "Review the current report before acknowledging it.", "STALE_REVIEW")
    valid(team.can_acknowledge(db,report), "Acknowledgement is unavailable for this report.")
    team.acknowledge(db,user,report)
    return {"support_status":"ACKNOWLEDGED"}


def accept(db, user, cid, body):
    serialize(db)
    case = team_case(db,user,cid,True)
    open_case(case)
    rows = reports(db,case)
    valid(rows and body.revision==team.revision(rows), "Review the updated case before accepting it.", "STALE_REVIEW")
    eligible = [r for r in rows if team.can_acknowledge(db,r)]
    valid(eligible, "There are no active reports to acknowledge.")
    added = sum(team.acknowledge(db,user,r) for r in eligible)
    if added:
        audit(db,user,"CASE_ACCEPTED","case",case.case_id)
    return {"accepted":True, "new_acknowledgements":added}
