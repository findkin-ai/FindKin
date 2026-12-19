"""Frozen CPU inference on consented case evidence. No study, training or gallery imports."""
import math
import os
import time
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from threading import Lock

import cv2
import numpy as np
from sqlalchemy import Float, cast, func, literal, or_, select

from app import core, images, photo_review
from app.database import Session, audit, serialize
from app.database.schema import Audit, Case, Embedding, Model, Photo, Report, User, Vector, portable, deferred
from app.matching import EmptySearch, MAX_CANDIDATES, Reference, ReviewResult

ROOT = Path(os.getenv("MODEL_ROOT", Path(__file__).resolve().parents[2] / "models"))
DETECTOR = "operational/face_detection_yunet_2023mar.onnx"
ENCODER = "weights/FindKin_M04_v001.onnx"
DIGESTS = {
    DETECTOR: "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ENCODER: "a95d3ad78f97edac9607fe5ffee7c046671eabc841369d0161686c5d994e0a96",
}
NAME = "FindKin M04 ResNet-18 + ArcFace"
DIMENSION = 512
PARAMETERS = 24_020_736
# Pairwise research operating point only. Never a validated multi-photo cutoff.
THRESHOLD = 0.21978530287742618
CONTRACT = dict(detector=DIGESTS[DETECTOR], encoder=DIGESTS[ENCODER],
                alignment="yunet-five-point-arcface-112-rgb-v1", normalization="l2",
                input="NCHW FP32 (pixel-127.5)/127.5", backbone="IResNet-18",
                opencv=cv2.__version__, aggregation="max_photo_cosine", threshold=THRESHOLD,
                evaluation="research-pairwise-only", multi_photo_validated=False)
VERSION = "M04-v001-" + sha256(repr(CONTRACT).encode()).hexdigest()[:20]


def local_demo():
    return core.env == "test" or (
        core.env == "development" and core.origin in ("http://localhost:3000", "http://127.0.0.1:3000")
        and os.getenv("FINDKIN_M04_LOCAL_DEMO") == "1")


OPEN = ("PENDING_REVIEW", "ACTIVE", "UNDER_VERIFICATION")
LOCK = Lock()


class Cosine:
    higher_is_better = True

    @staticmethod
    def qualifies(score, threshold):
        return score is not None and math.isfinite(score) and threshold <= score <= 1

    @staticmethod
    def describe():
        return dict(label="Cosine similarity", metric="cosine", higher_is_better=True,
                    normalization="l2", aggregation="max_photo_cosine")


def unit(raw):
    value = np.asarray(raw, dtype=np.float32).reshape(-1)
    length = float(np.linalg.norm(value))
    if value.size != DIMENSION or not math.isfinite(length) or length < 1e-8:
        raise core.Problem("INVALID_EMBEDDING","Photo features unavailable.")
    return value / length


class Engine:
    def __init__(self):
        if not local_demo():
            raise core.Problem("MODEL_UNAVAILABLE", "M04 is restricted to local demos.")
        import onnxruntime as ort
        from research.model_adapter.insightface import align
        self.align = align
        for name, digest in DIGESTS.items():
            with (ROOT / name).open("rb") as f:
                from hashlib import file_digest
                if file_digest(f,"sha256").hexdigest() != digest:
                    raise core.Problem("CHECKSUM_FAILED","Model file failed integrity check.")
        self.detector = cv2.FaceDetectorYN.create(str(ROOT / DETECTOR), "", (320,320), 0.85, 0.3, 500)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        self.encoder = ort.InferenceSession(str(ROOT / ENCODER), sess_options=options,
                                            providers=["CPUExecutionProvider"])
        source, = self.encoder.get_inputs()
        target, = self.encoder.get_outputs()
        if (source.type != "tensor(float)" or source.shape[1:] != [3,112,112]
                or target.type != "tensor(float)" or target.shape[1:] != [DIMENSION]
                or target.name != "embedding"):
            raise ValueError("Unexpected M04 tensor contract")
        self.input_name = source.name
        self.detector.detect(np.zeros((320,320,3), np.uint8))
        self.embed(np.zeros((112,112,3), np.uint8))

    def embed(self, rgb):
        pixels = (rgb.astype(np.float32) - np.float32(127.5)) / np.float32(127.5)
        batch = np.ascontiguousarray(pixels.transpose(2,0,1)[None])
        return unit(self.encoder.run(["embedding"], {self.input_name: batch})[0])

    def extract(self, data, image_id):
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise core.Problem("INVALID_IMAGE","Stored image could not be decoded.")
        h,w = frame.shape[:2]
        scale = min(1., 640 / max(h,w))
        sample = cv2.resize(frame, (max(1,round(w*scale)),max(1,round(h*scale))), interpolation=cv2.INTER_AREA)
        with LOCK:
            self.detector.setInputSize((sample.shape[1], sample.shape[0]))
            _, faces = self.detector.detect(sample)
            if faces is None or len(faces)!=1 or min(faces[0][2:4])/scale < 48:
                code = "MULTIPLE_FACES" if faces is not None and len(faces)>1 else "NO_USABLE_FACE"
                problem = core.Problem(code, images.MESSAGES[code])
                problem.image_id = image_id
                raise problem
            face = faces[0].copy()
            face[:14] /= scale
            from research.model_adapter.registry import ModelError
            try:
                aligned = self.align(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), face[4:14].reshape(5,2))
            except ModelError as exc:
                problem = core.Problem("NO_USABLE_FACE", images.MESSAGES["NO_USABLE_FACE"])
                problem.image_id = image_id
                raise problem from exc
            return self.embed(aligned)


@lru_cache(maxsize=1)
def _load(signature):
    return Engine()


def engine():
    if not local_demo():
        raise core.Problem("MODEL_UNAVAILABLE", "Restricted to local demos.")
    try:
        files = [(ROOT / name).stat() for name in DIGESTS]
        return _load(tuple((f.st_mtime_ns, f.st_size, f.st_ino) for f in files))
    except Exception as exc:
        raise core.Problem("MODEL_UNAVAILABLE", "M04 loading failed.") from exc


def compatible(model):
    return bool(local_demo() and model and model.is_active and model.validation_status=="VALIDATED" and
                model.model_name==NAME and model.version==VERSION and model.weights_checksum==DIGESTS[ENCODER]
                and model.preprocessing_config==CONTRACT and model.embedding_dimension==DIMENSION
                and model.similarity_threshold==THRESHOLD and model.parameter_count==PARAMETERS)


def install():
    """Owner-only preflight after migrations. Never grant model writes to the case worker."""
    if core.mode != "operational" or deferred:
        raise RuntimeError("Operational mode requires vector storage.")
    if core.env == "production":
        raise RuntimeError("MODEL_UNAVAILABLE: M04 is not approved for public live matching.")
    engine()
    with Session.begin() as db:
        serialize(db)
        register(db)


def register(db):
    """Register in the caller's serialized owner transaction after engine preflight."""
    row = db.scalar(select(Model).filter_by(is_active=True))
    if compatible(row):
        # A temporary manual fallback must not consume a previously authorized search.
        for report in db.scalars(select(Report).where(*eligible(),
                Report.processing_status=="FAILED", Report.processing_error_code=="MODEL_UNAVAILABLE")):
            report.processing_status, report.processing_error_code = "QUEUED", None
            audit(db,None,"RESUME_INFERENCE","report",report.report_id)
        return
    if row:
        if row.model_name != NAME:
            raise RuntimeError("An unrelated model is active. Retire it explicitly before switching.")
        row.is_active = False
        db.flush()
    model = db.scalar(select(Model).filter_by(model_name=NAME,version=VERSION))
    if not model:
        model = Model(model_name=NAME, version=VERSION, weights_path=ENCODER,
            weights_checksum=DIGESTS[ENCODER], preprocessing_config=CONTRACT, embedding_dimension=DIMENSION,
            parameter_count=PARAMETERS, similarity_threshold=THRESHOLD, validation_status="VALIDATED")
        db.add(model)
    model.is_active, model.activated_at = True, core.now()
    if not compatible(model):
        raise RuntimeError("Existing model contract conflicts with the selected version.")
    db.flush()
    audit(db,None,"ACTIVATE_INFERENCE","model",model.model_version_id)
    # Only opted-in live cases can ever be reindexed. No historical research backfill.
    for r in db.scalars(select(Report).where(*eligible())):
        r.processing_status, r.processing_lease_until, r.processing_error_code = "QUEUED", None, None
        photo_review.invalidate_pairs(db, r)


def eligible():
    return (Report.matching_consent.is_(True), Report.manual_intake.is_(False),
            Report.consent_or_authorization_recorded_at.is_not(None), Report.report_status.in_(OPEN),
            or_(Report.photo_review.is_(None), Report.photo_review != photo_review.CORRECTION),
            Report.case_id.in_(select(Case.case_id).where(Case.case_status.in_(OPEN))),
            Report.user_id.in_(select(User.user_id).where(User.is_active, User.email_verified)),
            ~select(Audit.log_id).where(Audit.resource_id==Report.report_id,
                Audit.resource_type=="report",Audit.action=="RETENTION_REQUEST").exists())


def searchable(db, report):
    return bool(report and db.scalar(select(Report.report_id).where(
        Report.report_id==report.report_id,*eligible())))


def scope(report, model):
    return sha256(f"{report.report_id}:{report.review_revision}:{model.model_version_id}".encode()).hexdigest()


def rank(db, r, model, vectors):
    # Search every eligible opposite report, including unknown gender and all age gaps.
    conditions = [*eligible(), Report.report_type!=r.report_type, Report.case_id!=r.case_id,
        Photo.validation_status=="VALID", Photo.deleted_at.is_(None), Photo.storage_key.is_not(None),
        Embedding.model_version_id==model.model_version_id, Embedding.alignment_digest.is_not(None)]
    if r.gender != "UNKNOWN":
        conditions.append(Report.gender.in_((r.gender, "UNKNOWN")))
    statement = (select(Report.report_id, Report.case_id, Embedding.embedding).select_from(Report)
        .join(Photo, Photo.report_id==Report.report_id).join(Embedding,Embedding.image_id==Photo.image_id)
        .where(*conditions))
    if db.bind.dialect.name=="postgresql" and not portable:
        distance = Embedding.embedding.op("<=>", return_type=Float)
        values = [distance(cast(literal(v.tolist(), type_=Vector()),Vector())) for v in vectors]
        closest = func.min(func.least(*values))
        stmt = (statement.with_only_columns(Report.report_id,Report.case_id,closest)
                .group_by(Report.report_id,Report.case_id).having(closest<=1-THRESHOLD)
                .order_by(closest,Report.report_id).limit(MAX_CANDIDATES))
        scores = ((rid,cid,min(1.,1.-float(d))) for rid,cid,d in db.execute(stmt))
    else:
        # Deterministic reference implementation for disposable SQLite and JSON-vector tests.
        best = {}
        stack = np.stack(vectors)
        for rid,cid,other in db.execute(statement):
            score = min(1.,float((stack @ unit(other)).max()))
            if score>=THRESHOLD:
                best[(rid,cid)] = max(score,best.get((rid,cid),-1.))
        scores = sorted(((k[0],k[1],v) for k,v in best.items()), key=lambda x:(-x[2],x[0]))
    seen, result = set(), []
    for rid,cid,score in scores:
        if cid not in seen:
            seen.add(cid)
            result.append(Reference(db.get(Report,rid),model.model_version_id,score,THRESHOLD))
            if len(result)==MAX_CANDIDATES:
                break
    return tuple(result)


class Operational:
    name = "operational"

    def authorized(self, model):
        if not compatible(model):
            return False
        try:
            return engine() is not None
        except (OSError, cv2.error, core.Problem):
            return False

    def score_rule(self, model):
        return Cosine() if self.authorized(model) else None

    def permits_followup(self, db, report, model, token):
        return (self.authorized(model) and token==scope(report,model) and searchable(db,report)
                and report.report_type=="FOUND")

    def permits(self, db, pair, model):
        a,b = [db.get(Report,k) for k in (pair.query_report_id,pair.matched_report_id)]
        return (searchable(db,a) and searchable(db,b) and a.report_type!=b.report_type
                and a.case_id!=b.case_id and compatible(model))

    def review(self, db, report):
        if not report.matching_consent:
            return ReviewResult()
        if not searchable(db,report):
            raise core.Problem("SEARCH_REVIEW_NEEDED", "The report needs review before comparison.")
        model = db.scalar(select(Model).filter_by(is_active=True))
        if not compatible(model):
            raise core.Problem("MODEL_UNAVAILABLE","Matching is unavailable.")
        runtime = engine()
        vectors, pending = [], []
        for photo in photo_review.photos(db,report):
            if photo.validation_status!="VALID" or not photo.storage_key:
                raise core.Problem("INVALID_IMAGE","Check report evidence.")
            cached = db.scalar(select(Embedding).filter_by(image_id=photo.image_id,
                                                        model_version_id=model.model_version_id))
            digest = sha256(f"{VERSION}:{photo.storage_key}:{photo.file_hash}".encode()).hexdigest()
            if cached and cached.alignment_digest==digest:
                vector = unit(cached.embedding)
            else:
                if cached:
                    db.delete(cached)
                vector = runtime.extract(images.objects.read(photo.storage_key),photo.image_id)
                pending.append(Embedding(image_id=photo.image_id, model_version_id=model.model_version_id,
                                         alignment_digest=digest,embedding=vector.tolist()))
            vectors.append(vector)
        if not vectors:
            raise core.Problem("NO_EVIDENCE","No private photos to compare.")
        matches = rank(db,report,model,vectors)
        db.flush()
        db.add_all(pending)
        db.flush()
        audit(db,None,"PHOTO_SEARCH_COMPLETED","report",report.report_id)
        empty = EmptySearch(model.model_version_id, scope(report, model)) if not matches else None
        return ReviewResult(matches, empty)


def readiness(row):
    present = all((ROOT / name).is_file() for name in DIGESTS)
    valid = Operational().authorized(row)
    pulse = core.root / "pulse"
    running = pulse.is_file() and 0 <= time.time()-pulse.stat().st_mtime < 90
    return dict(name="YuNet + M04 v001", downloaded=present, loaded=valid, validated=valid, active=valid and running,
                dimension=DIMENSION, parameters=PARAMETERS, limit=MAX_CANDIDATES,
                scoring=Cosine.describe(), requested_threshold=THRESHOLD, registered_threshold=THRESHOLD,
                pilot=core.env!="production", message=(
                "Local demo only. Pairwise research threshold, unvalidated for multi-photo matching."
                if valid and running else "MODEL_UNAVAILABLE. Check model integrity, registration and worker health."))


if __name__ == "__main__":
    if core.mode=="operational":
        install()
        print("YuNet and M04 verified. CPU inference ready.", VERSION)
