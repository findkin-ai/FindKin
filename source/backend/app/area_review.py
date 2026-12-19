"""Restricted report cross-references for the local Authority network."""
from sqlalchemy import func, select
from app import core
from app.database.schema import Audit, Case, Report
from app.matching import MAX_CANDIDATES
from app.event_dates import ZONE


def calendar_day(report):
    if not report.event_datetime or report.event_time_precision == "UNKNOWN":
        return None
    when = core.utc_instant(report.event_datetime)
    if report.event_time_precision == "EXACT":
        when = when.astimezone(ZONE)
    return when.date()


def withheld():
    return select(Audit.log_id).where(Audit.resource_type == "report", Audit.action == "RETENTION_REQUEST",
                                      Audit.resource_id == Report.report_id).exists()


def same_area(db, case, reports):
    """Use only area text and chronology. These references never create an identity link."""
    if len(reports) != 1 or case.case_status not in ("PENDING_REVIEW", "ACTIVE", "UNDER_VERIFICATION"):
        return []
    subject = reports[0]
    if (not subject.event_location or subject.report_status in ("WITHDRAWN","CLOSED","LINKED")
            or db.scalar(select(Report.report_id).where(Report.report_id==subject.report_id,withheld()))):
        return []
    area = subject.event_location.strip().lower()
    if len(area) < 3 or area in {"unknown","n/a","unsure","not known"}:
        return []
    q = (select(Report).join(Case).where(
        Report.case_id != case.case_id, Report.report_type != subject.report_type,
        Case.case_status.in_(("PENDING_REVIEW","ACTIVE","UNDER_VERIFICATION")),
        Report.report_status.in_(("PENDING_REVIEW","ACTIVE","UNDER_VERIFICATION")),
        ~withheld(), func.lower(func.trim(Report.event_location)) == area)
        .order_by(Report.created_at.desc(), Report.report_id))
    result = []
    for report in db.scalars(q.execution_options(yield_per=100)):
        missing,found = (subject,report) if subject.report_type=="MISSING" else (report,subject)
        first,second = calendar_day(missing),calendar_day(found)
        if (first and second and first > second and
                "APPROXIMATE" not in (missing.event_time_precision,found.event_time_precision)):
            continue
        result.append(dict(case_id=report.case_id,kind=report.report_type,
            day=calendar_day(report), precision=report.event_time_precision))
        if len(result)==MAX_CANDIDATES:
            break
    return result
