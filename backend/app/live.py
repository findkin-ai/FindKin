"""Cookie-authenticated invalidation stream. No payload contains case or user data."""
import asyncio
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func
from starlette.concurrency import run_in_threadpool

from app import auth, core
from app.database import Session
from app.database.schema import Audit, Case, Notice, Officer, Pair, Report, User

router = APIRouter()


def snapshot(request, uid):
    # Never retain a connection, role or approval between ticks.
    with Session() as db:
        user = auth.current(request, db)
        core.require(uid==user.user_id)
        owned = Notice.user_id == uid

        def count(table, *filters):
            return select(func.count()).select_from(table).where(*filters).scalar_subquery()

        def last(field, *filters):
            return select(func.max(field)).where(*filters).scalar_subquery()

        fields = [count(Notice, owned), last(Notice.created_at, owned), last(Notice.read_at, owned)]
        if user.role in auth.PUBLIC:
            from app.matching import pair_filter
            ids = select(Report.report_id).where(Report.user_id==uid)
            fields += [last(Pair.updated_at,pair_filter(ids)),count(Report,Report.user_id==uid), last(Report.updated_at,Report.user_id==uid)]
        else:
            fields += [count(Report),last(Report.updated_at),last(Case.updated_at),last(Pair.updated_at),
                       last(Audit.created_at, Audit.action.in_(("REPORT_ACK","CONTACT","RETENTION_REQUEST","OWNER_CALLBACK","AUTHORITY_MFA_READY"))),
                       last(Officer.updated_at)]
            if user.role=="ADMIN":
                fields.extend([count(User),last(User.updated_at),count(Officer)])
        return tuple(db.execute(select(*fields)).one())


@router.get("/updates",response_class=StreamingResponse)
def updates(request: Request, user: auth.SignedIn):
    uid = user.user_id
    async def events():
        previous = None
        tick = 0
        try:
            while not await request.is_disconnected():
                state = await run_in_threadpool(snapshot, request, uid)
                if state != previous:
                    yield "data: refresh\n\n"
                elif tick % 12 == 0:
                    yield ": keepalive\n\n"
                previous = state
                tick += 1
                await asyncio.sleep(1)
        except core.Problem:
            yield "event: revoked\ndata: sign-in\n\n"
        except Exception:
            yield "event: unavailable\ndata: retry\n\n"
    return StreamingResponse(events(),media_type="text/event-stream",headers={"X-Accel-Buffering":"no"})
