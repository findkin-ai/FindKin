"""Retryable deletion of private files after account removal commits."""
from uuid import UUID

from sqlalchemy import or_, select
from app import images
from app.auth import mail
from app.database import Session, audit, serialize
from app.database.schema import ErasureJob, Photo


def purge_files(job):
    owner = str(UUID(job.user_id))
    for key in job.object_keys:
        images.objects.delete(key)  # Strict UUID object keys. Missing files are already gone.
    for kind in ("email", "phone", "reset"):
        (mail / f"{owner}.{kind}").unlink(missing_ok=True)
    root = images.staging.resolve()
    folder = root / owner
    if folder.resolve() != folder:
        raise ValueError("Unexpected staging path.")
    if folder.exists():
        for item in folder.iterdir():
            if item.resolve() != item or str(UUID(item.name)) != item.name:
                raise ValueError("Unexpected upload path.")
            for name in ("source", "full", "thumb", "info"):
                (item / name).unlink(missing_ok=True)
            item.rmdir()
        folder.rmdir()


def enqueue(db, owner, photos):
    keys = {key for photo in photos for key in
            (photo.storage_key, photo.thumbnail_storage_key, photo.source_storage_key) if key}
    # Another report may still reference the same bytes. Its own cleanup owns that object.
    if keys:
        shared = db.execute(select(Photo.storage_key, Photo.thumbnail_storage_key, Photo.source_storage_key)
            .where(or_(Photo.storage_key.in_(keys), Photo.thumbnail_storage_key.in_(keys),
                       Photo.source_storage_key.in_(keys))))
        for row in shared:
            keys.difference_update(row)
    db.add(ErasureJob(user_id=owner, object_keys=sorted(keys)))


def finish(owner):
    with Session.begin() as db:
        serialize(db)
        job = db.get(ErasureJob, owner)
        if not job:
            return True
        try:
            purge_files(job)
        except (OSError, ValueError):
            return False
        audit(db, None, "ACCOUNT_FILES_REMOVED", "user", owner)
        db.delete(job)
    return True


def retry():
    with Session() as db:
        pending = list(db.scalars(select(ErasureJob.user_id).order_by(ErasureJob.created_at)))
    for owner in pending:
        finish(owner)
