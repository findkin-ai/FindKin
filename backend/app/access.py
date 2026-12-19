from typing import Literal
from uuid import UUID

from fastapi import Header
from sqlalchemy import select

from app.coordination import team_case
from app.core import exists, require, valid
from app.database import audit
from app.database.schema import Case, Report

PURPOSES = {"SAFEGUARDING", "AUDIT", "RETENTION"}


def purpose(x_purpose: str = Header(default="")):
    require(x_purpose in PURPOSES, "PURPOSE_REQUIRED", "Select a documented oversight purpose.")
    return x_purpose


def action_key(idempotency_key: UUID = Header()):
    return str(idempotency_key)


def open_case(case):
    valid(case.case_status not in ("REUNITED", "CLOSED", "MERGED"), "This case is no longer active.", "CASE_INACTIVE")


def reports(db, case):
    return list(db.scalars(select(Report).filter_by(case_id=case.case_id).order_by(Report.created_at)))


def staff_access(db, user, case, reason=None):
    if user.role == "ADMIN":
        purpose(reason)
    else:
        require(user.role == "AUTHORITY")
        team_case(db, user, case.case_id)
    audit(db, user, "VIEW_CASE", "case", case.case_id, reason)
