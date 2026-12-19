from sqlalchemy import select
from app import core
from app.database.schema import Audit

ENABLED = "AI_MATCHING_ENABLED"
DISABLED = "AI_MATCHING_DISABLED"
UNAVAILABLE = "AI matching is OFF. An authorized, validated private model runtime must be deployed before enabling it."

def enabled(db):
    event = db.scalar(select(Audit).where(
        Audit.resource_type == "model_release",
        Audit.action.in_((ENABLED, DISABLED)),
    ).order_by(Audit.created_at.desc(), Audit.log_id.desc()).limit(1))
    return bool(event and event.action == ENABLED)

def permits(db):
    return core.env != "production" or enabled(db)

def status(db, raw=None):
    if raw is None:
        from app.model_status import readiness
        raw = readiness(db)
    ready = core.mode == "operational" and all(raw.get(k) for k in ("active", "loaded", "validated"))
    selected = enabled(db)
    active = bool(ready and selected)
    return {"enabled": selected, "available": bool(ready), "active": active,
            "message": "AI matching is enabled." if active else ("AI matching is disabled." if ready else UNAVAILABLE)}
