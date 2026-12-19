"""Owner-initiated callbacks and account-independent routing to the approved local team."""
from uuid import UUID
from fastapi import APIRouter
from sqlalchemy import select
from app import auth, coordination, core
from app.access import open_case
from app.database import audit, notify, serialize
from app.database.schema import Audit, Case, Pair, Report, User
from app.matching import ELIGIBLE

router = APIRouter()
ASK = "OWNER_CALLBACK"
OUTCOMES = {"REACHED", "ATTEMPTED", "FOLLOW_UP"}


def callback_states(db, reports):
    ids = [r.report_id for r in reports]
    if not ids:
        return {}
    events = db.scalars(select(Audit).where(
        Audit.resource_id.in_(ids), Audit.resource_type == "report", Audit.action_status == "OK",
        Audit.action.in_((ASK, "CONTACT"))).order_by(Audit.created_at.desc(), Audit.log_id.desc()))
    states = {}
    for event in events:
        if event.resource_id in states:
            continue
        outcome = "REQUESTED" if event.action == ASK else next(
            (suffix for suffix in OUTCOMES if (event.reason_code or "").endswith("_"+suffix)), None)
        if outcome:
            states[event.resource_id] = dict(state=outcome, updated=event.created_at)
    if core.mode=="operational":
        from app.matching import active_links, pair_filter
        for pair in db.scalars(active_links(db).where(pair_filter(ids))):
            for rid in (pair.query_report_id, pair.matched_report_id):
                if rid in ids and (rid not in states or core.utc_instant(states[rid]["updated"]) < core.utc_instant(pair.created_at)):
                    states[rid] = dict(state="REQUESTED", updated=pair.created_at)
    return states


def owner_state(db, report):
    case = db.get(Case, report.case_id)
    if not case or case.case_status not in ELIGIBLE or not coordination.can_acknowledge(db, report):
        return None
    available = db.scalar(coordination.verified().limit(1)) is not None
    latest = callback_states(db, [report]).get(report.report_id, {"state":"NONE"})
    return {**latest, "network_available": available, "can_request": latest["state"] != "REQUESTED"}


@router.post("/reports/{rid}/callback")
def callback(rid: UUID, user: auth.Owner, db: auth.DB):
    serialize(db)
    report = core.exists(db.scalar(select(Report).where(Report.report_id == str(rid),
        Report.user_id == user.user_id).with_for_update()))
    open_case(db.get(Case, report.case_id))
    state = owner_state(db, report)
    core.valid(state, "A callback is unavailable for this report.")
    if not state["can_request"]:
        return state
    auth.rate(("callback",user.user_id), 5, 3600)
    audit(db, user, ASK, "report", report.report_id)
    key = core.uid()
    if state["network_available"]:
        coordination.broadcast(db,report.case_id,"CONTACT_REQUEST","Callback requested",
            "Open the report, check the contact history and use the account contact details.",
            key,report.report_id)
    else:
        alert_admins(db, key)
    return owner_state(db, report)


def alert_admins(db, key):
    for uid in db.scalars(select(User.user_id).where(User.role=="ADMIN",User.is_active.is_(True))):
        notify(db,uid,"SYSTEM_ALERT","Authority coverage needed",
               "Open reports are waiting. Check the approved Authority list.",
               "coverage:"+key+":"+uid)


def on_approval(db, profile):
    # An open queue is visible to every verified officer. Send a single digest for the backlog.
    db.flush()
    if not db.scalar(coordination.verified().where(User.user_id==profile.user_id)):
        return
    waiting = select(Report).join(Case).where(Case.case_status.in_(ELIGIBLE),
        Report.report_status.notin_(("CLOSED","WITHDRAWN")),
        ~select(Audit.log_id).where(Audit.resource_type=="report",
            Audit.resource_id==Report.report_id,Audit.action=="RETENTION_REQUEST").exists())
    if core.mode=="operational":
        from app.matching import matched_cases
        waiting = waiting.where(Case.case_id.in_(matched_cases(db)) | Case.case_id.in_(coordination.support_cases()))
    if db.scalar(waiting.limit(1)):
        notify(db,profile.user_id,"AUTHORITY_REVIEW_REQUIRED","Open reports need review",
               "Open Cases to review current reports and outstanding callback requests.",
               "queue:"+core.uid())


def contact_update(db, report, outcome):
    messages = {
        "ATTEMPTED":"An officer recorded an attempt to reach you. Check your contact details.",
        "REACHED":"An officer recorded that they reached you. If this is incorrect, request another call.",
        "FOLLOW_UP":"An officer recorded that follow-up is needed. Keep your phone available."
    }
    notify(db,report.user_id,"CASE_UPDATE","Contact update",messages[outcome],
           "contact-update:"+core.uid(),report=report.report_id)
