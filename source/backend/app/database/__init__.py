from contextvars import ContextVar

from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import sessionmaker

from app.core import database
from .schema import Audit, Notice, Vector

engine = create_engine(database, pool_pre_ping=True, pool_size=4, max_overflow=2,
                       hide_parameters=True)
if engine.dialect.name == "postgresql":
    engine.dialect.ischema_names = {**engine.dialect.ischema_names, "vector": Vector}
if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def setup(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=15000")
        connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def begin(connection):
        connection.exec_driver_sql("BEGIN IMMEDIATE")


Session = sessionmaker(engine, expire_on_commit=False)
request_id = ContextVar("request_id", default=None)


def transaction():
    with Session() as db:
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            from app.images import objects
            for key in db.info.get("new_keys", []):
                objects.delete(key)
            if actor := db.info.get("blocked_reuse"):
                # Persist the denial only, after rolling back the attempted case.
                from .schema import User
                with db.begin():
                    audit(db, db.get(User, actor), "PHOTO_REUSE_BLOCKED", "report", status="DENIED")
            raise
        else:
            import shutil
            for folder in db.info.get("consumed", []):
                shutil.rmtree(folder, ignore_errors=True)


def serialize(db):
    # One local writer for operations spanning two case roots or multiple photos.
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(816023)"))


def audit(db, user, action, kind="user", rid=None, reason=None, status="OK"):
    db.add(Audit(user_id=user.user_id if user else None, resource_id=rid,
                 resource_type=kind, action=action, reason_code=reason,
                 request_id=request_id.get(), action_status=status))


def notify(db, owner, kind, title, message, key, case=None, report=None):
    if not db.scalar(select(Notice).where(Notice.dedupe_key == key)):
        db.add(Notice(user_id=owner, notification_type=kind, title=title,
                      message=message, case_id=case, report_id=report, dedupe_key=key))
