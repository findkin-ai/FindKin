import hashlib
import io
import json
import re
import shutil
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app import core, submission_groups
from app.core import Problem, now, uid, valid
from sqlalchemy import select, or_
from app.database.schema import Photo, Report

cv2.setNumThreads(1)
MAX_PIXELS = 25_000_000
slot = threading.BoundedSemaphore(1)
detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
profile = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml")
MESSAGES = {
    "LOW_IMAGE_QUALITY": "This photo is too blurry or low quality to process reliably. Please upload a clear, well-lit photo.",
    "NO_USABLE_FACE": "We could not detect a clear face in this photo. Please upload a photo in which the face is clearly visible.",
    "MULTIPLE_FACES": "Multiple faces were detected. Please upload a photograph containing only the intended individual.",
    "IMAGE_PROCESSING_FAILED": "We could not process this photo. Please try uploading a clearer photo.",
    "UNSUPPORTED_IMAGE": "Please choose a JPEG, PNG or WebP photograph. Animated files are unsupported.",
    "INVALID_IMAGE": "This image is invalid or damaged. Please upload a valid JPEG, PNG, or WebP photo.",
    "FILE_TOO_LARGE": "This photo exceeds the 20 MB upload limit. Please choose a smaller photo.",
    "PROCESSING_UNAVAILABLE": "Photo processing is temporarily unavailable. Your details remain in this open form. Please try again later.",
}


def reject(code):
    raise Problem(code, MESSAGES[code], 503 if code == "PROCESSING_UNAVAILABLE" else 422)


def profile_faces(gray, front):
    """Allow side views on intake. Merge overlapping detections of the same face."""
    if profile.empty():
        if front:
            return front
        reject("PROCESSING_UNAVAILABLE")
    boxes = list(front)
    for flipped in (False, True):
        scan = cv2.flip(gray, 1) if flipped else gray
        for rect in profile.detectMultiScale(scan, 1.1, 8, minSize=(56, 56)):
            x, y, w, h = map(int, rect)
            if flipped:
                x = gray.shape[1] - x - w
            for a, b, width, height in boxes:
                overlap = (max(0, min(x+w, a+width) - max(x, a)) *
                           max(0, min(y+h, b+height) - max(y, b)))
                if overlap >= 0.5 * min(w*h, width*height):
                    break
            else:
                boxes.append((x, y, w, h))
    return boxes


def check_face(image):
    return checked_region(image, include_profiles=True)[0]


def checked_region(image, *, include_profiles=False):
    """Keep frontal-only research preprocessing separate from intake view guidance."""
    sample = image.copy()
    sample.thumbnail((1024, 1024))
    gray = cv2.cvtColor(np.asarray(sample), cv2.COLOR_RGB2GRAY)
    if include_profiles:
        if min(gray.shape) < 64:
            raise Problem("LOW_IMAGE_QUALITY", "This image is too small. Upload a larger original photo.", 422)
        if gray.std() < 2:
            raise Problem("LOW_IMAGE_QUALITY", "Too little detail is visible. Try a photo with better lighting.", 422)
    elif min(gray.shape) < 128 or gray.std() < 12 or gray.mean() < 25 or gray.mean() > 238:
        reject("LOW_IMAGE_QUALITY")
    if detector.empty():
        reject("PROCESSING_UNAVAILABLE")
    faces = detector.detectMultiScale(gray, 1.1, 5, minSize=(56, 56))
    if include_profiles and len(faces) <= 1:
        faces = profile_faces(gray, [tuple(map(int, face)) for face in faces])
    if len(faces) != 1:
        reject("MULTIPLE_FACES" if len(faces) else "NO_USABLE_FACE")
    x, y, w, h = faces[0]
    crop = gray[y:y+h, x:x+w]
    if include_profiles:
        # Background brightness and original resolution are poor measures of facial detail.
        if crop.mean() < 18 or crop.mean() > 245 or crop.std() < 8:
            raise Problem("LOW_IMAGE_QUALITY", "The face needs better lighting or contrast. Try another photo.", 422)
        if min(crop.shape) > 112:
            crop = cv2.resize(crop, (112, 112), interpolation=cv2.INTER_AREA)
    score = float(cv2.Laplacian(crop, cv2.CV_64F).var())
    if score < (10 if include_profiles else 35):
        reject("LOW_IMAGE_QUALITY")
    sx, sy = image.width / sample.width, image.height / sample.height
    return score, tuple(round(n) for n in (x*sx, y*sy, (x+w)*sx, (y+h)*sy))


def webp(image, side, target):
    sample = image.copy()
    sample.thumbnail((side, side), Image.Resampling.LANCZOS)
    for quality in (92, 86, 80, 76):
        out = io.BytesIO()
        sample.save(out, format="WEBP", quality=quality, method=4)
        if out.tell() <= target:
            break
    return out.getvalue(), sample.size


class PrivateDisk:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)

    def path(self, key):
        if not re.fullmatch(r"[0-9a-f-]{36}\.(webp|png)", key):
            raise ValueError("Invalid private key")
        return self.root / key

    def save(self, data, suffix="webp"):
        key = uid() + "." + suffix
        self.path(key).write_bytes(data)
        return key

    def delete(self, key):
        self.path(key).unlink(missing_ok=True)

    def read(self, key):
        return self.path(key).read_bytes()


objects = PrivateDisk(core.root / "objects")
staging = core.root / "staging"
staging.mkdir(mode=0o700, exist_ok=True)


def source_deadline(digest):
    """Native study intake can retain only previously approved files, for at most 30 days."""
    if core.source_days:
        return now() + timedelta(days=core.source_days)
    if not core.research_enabled:
        return None
    path = core.root / "research-intake.json"
    if not path.is_file():
        return None
    try:
        policy = json.loads(path.read_text(encoding="utf8"))
        expiry = datetime.fromisoformat(policy["expires_at"])
        if not expiry.tzinfo or not isinstance(policy["photo_sha256"], list):
            return None
        expiry = expiry.astimezone(timezone.utc)
        if (policy["consent_recorded"] is True and policy["approval_reference"]
                and digest in set(policy["photo_sha256"]) and now() < expiry <= now()+timedelta(days=30)):
            return expiry
    except (ValueError,KeyError,TypeError,OSError):
        return None
    return None


def pixel_digest(image):
    """Hash oriented RGB pixels independently of the file name, encoding and metadata."""
    pixels = hashlib.sha256(str(image.size).encode())
    for start in range(0, image.height, 128):
        pixels.update(image.crop((0, start, image.width, min(start + 128, image.height))).tobytes())
    return pixels.hexdigest()


def decode_photo(data, mime):
    """Shared format and size checks before any upload is retained or used."""
    if len(data) > core.max_bytes:
        reject("FILE_TOO_LARGE")
    if mime not in ("image/png","image/jpeg","image/webp"):
        reject("UNSUPPORTED_IMAGE")
    try:
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as src:
            if getattr(src,"is_animated",False):
                reject("UNSUPPORTED_IMAGE")
            if (src.width * src.height > MAX_PIXELS
                    or Image.MIME.get(src.format) != mime):
                reject("INVALID_IMAGE")
            src.verify()
        with Image.open(io.BytesIO(data)) as src:
            image = ImageOps.exif_transpose(src).convert("RGB")
            image.info.clear()
    except (Image.DecompressionBombError, UnidentifiedImageError, OSError, SyntaxError, ValueError, EOFError, OverflowError):
        reject("INVALID_IMAGE")
    return image


def stage(data, mime, owner, face_validator=None):
    if not slot.acquire(timeout=15):
        reject("PROCESSING_UNAVAILABLE")
    folder = staging / owner / uid()
    try:
        image = decode_photo(data, mime)
        quality = (face_validator or check_face)(image)
        full, size = webp(image, 1600, 100_000)
        thumb, _ = webp(image, 320, 20_000)
        folder.mkdir(parents=True, mode=0o700)
        (folder / "full").write_bytes(full)
        (folder / "thumb").write_bytes(thumb)
        digest = hashlib.sha256(data).hexdigest()
        if source_deadline(digest):
            image.save(folder / "source", format="PNG", compress_level=2)
        info = dict(file_hash=digest, width=size[0], height=size[1],
                    quality_score=quality, original_size_bytes=len(data), compressed_size_bytes=len(full))
        info["pixel_digest"] = pixel_digest(image)
        (folder / "info").write_text(json.dumps(info))
        return {"upload_id": folder.name, "status": "QUALITY_CHECKED"}
    except Problem:
        raise
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        reject("PROCESSING_UNAVAILABLE")
    finally:
        slot.release()


def check_reuse(db, report_id, owner, batch):
    """The report writer lock covers this check and insertion. Never reveal another uploader."""
    if not batch:
        return
    files = {meta["file_hash"] for _, meta in batch}
    pixels = {meta["pixel_digest"] for _, meta in batch if meta.get("pixel_digest")}
    prior = select(Photo).join(Report).where(
        Photo.uploader_id == owner, Photo.deleted_at.is_(None),
        Report.user_id == owner, Report.report_status.notin_(("WITHDRAWN", "CLOSED")),
        or_(Photo.file_hash.in_(files), Photo.pixel_digest.in_(pixels),
            Photo.pixel_digest.is_(None) & Photo.compressed_size_bytes.in_(
                [meta["compressed_size_bytes"] for _, meta in batch])))
    for previous in db.scalars(prior):
        for pos, (folder, meta) in enumerate(batch, 1):
            same = previous.file_hash == meta["file_hash"] or (
                previous.pixel_digest and previous.pixel_digest == meta.get("pixel_digest"))
            # Before revision 005 only the encoded-file hash was kept. Compare an
            # identical optimized copy for those rows without decoding faces.
            if (not same and not previous.pixel_digest and previous.storage_key
                    and previous.compressed_size_bytes == meta["compressed_size_bytes"]
                    and (previous.width, previous.height) == (meta["width"], meta["height"])):
                try:
                    same = objects.read(previous.storage_key) == (folder / "full").read_bytes()
                except OSError as exc:
                    raise Problem("PROCESSING_UNAVAILABLE", MESSAGES["PROCESSING_UNAVAILABLE"], 503) from exc
            if same:
                if previous.report_id == report_id:
                    raise Problem("DUPLICATE_PHOTO", f"Photo {pos} is already in this report. Choose another photo.")
                db.info["blocked_reuse"] = owner
                raise Problem("PHOTO_ALREADY_REPORTED",
                    f"Photo {pos} is already in one of your open reports. Check My reports or replace the photo. Changing a name does not create a new report.", 409)


def staged_batch(owner, ids):
    """Resolve only this user's unexpired temporary uploads, in display order."""
    batch = []
    for pos, key in enumerate(ids, 1):
        folder = staging / owner / str(key)
        info = folder / "info"
        valid(info.is_file() and time.time() - info.stat().st_mtime < 3600,
              f"Photo {pos} expired. Retry that photo.", "UPLOAD_EXPIRED")
        meta = json.loads(info.read_text())
        batch.append((folder, meta))
    return batch


def set_issues(batch, owner, prior=()):
    files = {p.file_hash: 0 for p in prior}
    pixels = {p.pixel_digest: 0 for p in prior if p.pixel_digest}
    issues = {}
    for pos, (_, meta) in enumerate(batch, 1):
        first = files.setdefault(meta["file_hash"], pos)
        if fingerprint := meta.get("pixel_digest"):
            first = min(first, pixels.setdefault(fingerprint, pos))
        if first != pos:
            text = f"duplicates photo {first}" if first else "is already in this report"
            issues[pos] = ("DUPLICATE_PHOTO", f"Photo {pos} {text}. Replace it or remove it.")
    if not issues and core.research_enabled:
        for pos in sorted(submission_groups.conflicts(batch, prior, owner)):
            issues[pos] = ("DIFFERENT_PERSON", f"Photo {pos} is part of a mixed set. "
                           "Please upload photographs of the same individual.")
    return issues


def attach(db, report_id, owner, ids):
    batch = staged_batch(owner, ids)
    prior = list(db.scalars(select(Photo).filter_by(report_id=report_id)))
    issues = set_issues(batch, owner, prior)
    if issues:
        code, message = next(iter(issues.values()))
        raise Problem(code, message)
    check_reuse(db, report_id, owner, batch)
    attached = []
    for folder, meta in batch:
        photo = Photo(**meta, uploader_id=owner, report_id=report_id, face_detected=True, validation_status="VALID",
                      image_format="WEBP", mime_type="image/webp")
        until = source_deadline(meta["file_hash"])
        for source, name in (("full", "storage_key"), ("thumb", "thumbnail_storage_key"), ("source", "source_storage_key")):
            if (source != "source" or until) and (folder / source).exists():
                key = objects.save((folder / source).read_bytes(), "png" if source == "source" else "webp")
                setattr(photo, name, key)
                db.info.setdefault("new_keys", []).append(key)
        if photo.source_storage_key:
            photo.source_retention_until = until
        db.info.setdefault("consumed", []).append(folder)
        db.add(photo)
        attached.append(photo)
    db.flush()
    return attached


def expire_uploads():
    for path in staging.glob("*/*"):
        if path.is_dir() and time.time() - path.stat().st_mtime > 3600:
            shutil.rmtree(path, ignore_errors=True)
