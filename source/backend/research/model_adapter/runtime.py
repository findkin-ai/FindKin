"""Separate, explicitly authorized test corpus. Never processes arbitrary users."""
from datetime import datetime, timezone
from hashlib import sha256, file_digest
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Literal
from uuid import UUID
import os
import json

import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, PositiveInt, StrictBool
from sqlalchemy import select, update, and_

from app import core, images, photo_review
from research import consistency, scoring, search
from app.core import Problem
from app.database import audit, serialize
from app.database.schema import Audit, Case, Embedding, Report, Photo, Model, Pair
from app.matching import EmptySearch, Reference, ReviewResult, ELIGIBLE, MAX_CANDIDATES
from .registry import FACTORIES, ADAPTERS, ModelAdapter, ModelError


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    adapter: str = Field(min_length=2, max_length=100)
    name: str = Field(min_length=2, max_length=150)
    version: str = Field(min_length=1, max_length=40)
    dataset: str = Field(min_length=2, max_length=60)
    file: str = Field(pattern=r"^[a-zA-Z0-9_.-]+\.(onnx|safetensors)$")
    checksum: str = Field(pattern="^[a-f0-9]{64}$")
    license: str = Field(min_length=3)
    provenance: str = Field(min_length=5)
    input_size_wh: tuple[PositiveInt, PositiveInt]
    color: Literal["RGB", "BGR"]
    preprocessing: Literal["unaligned_resize_bilinear","insightface_five_point"]
    scaling: Literal["external_127_5","in_graph","channel_stats"]
    mean: tuple[float, float, float] | None = None
    std: tuple[float, float, float] | None = None
    dtype: Literal["float32"]
    output: Literal["batch_embedding"]
    dimension: int = Field(gt=0, le=16000)
    normalize: Literal["l2"]
    similarity: Literal["cosine"]
    threshold: float = Field(ge=-1, le=1)
    parameters: int = Field(gt=0, le=25_000_000)
    training_head_parameters: int | None = Field(default=None,ge=0)
    held_out_protocol: str = Field(min_length=10)
    evaluation_checksum: str = Field(pattern="^[a-f0-9]{64}$")
    approval_reference: str = Field(min_length=4)


class Authorization(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    expires_at: AwareDatetime
    approval_reference: str
    reports: set[UUID]
    allowed_checksums: set[str]
    landmarks: dict[str,list[tuple[float,float]]]
    consent_recorded: Literal[True]
    research_only: Literal[True]
    allowed_evaluations: set[str]
    cross_age_reports: set[UUID] = Field(default_factory=set)


class ValidationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    checksum: str
    version: str
    protocol: str
    threshold: float = Field(ge=-1,le=1)
    aggregation: Literal["max_photo_cosine"]
    approved: Literal[True]
    disjoint_validation_and_test: Literal[True]
    # Explicitly authorized report pairs, excluded from automatic calibration.
    holdout: list[tuple[UUID,UUID,StrictBool]] = Field(min_length=2)
    minimum_tar: float = Field(ge=0,le=1)
    maximum_far: float = Field(ge=0,le=1)
    consistency_study: consistency.ConsistencyStudy | None = None


def model_root():
    return Path(os.getenv("MODEL_ROOT", "models")).resolve()


def read_evaluation(digest):
    if len(digest)!=64 or any(char not in "0123456789abcdef" for char in digest):
        raise Problem("CALIBRATION_MISMATCH", "Invalid study digest.")
    path = core.root / "evaluation" / (digest + ".json")
    if path.resolve()!=path or not path.is_file() or path.stat().st_size > 2_000_000:
        raise Problem("CALIBRATION_REQUIRED", "A reviewed threshold study is required.")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise Problem("CALIBRATION_MISMATCH", "Evaluation checksum mismatch.")
    return ValidationReport.model_validate_json(raw.decode("utf-8-sig"))


def validation(manifest):
    report = read_evaluation(manifest.evaluation_checksum)
    scoring.calibrated_rule(manifest, report, model_root())
    if (report.checksum != manifest.checksum or report.version != manifest.version or
            report.protocol != manifest.held_out_protocol
            or {truth for _,_,truth in report.holdout} != {True, False}):
        raise Problem("CALIBRATION_MISMATCH", "Threshold and held-out protocol must match this export.")
    return report


def read_authorization():
    try:
        path = core.root / "research-authorization.json"
        if path.resolve()!=path or not path.is_file():
            raise ValueError()
        return Authorization.model_validate_json(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as cause:
        raise Problem("AUTHORIZATION_REQUIRED","Missing or invalid research approval.") from cause


def permission(manifest):
    policy = read_authorization()
    if any(not value.strip() or value.strip().upper().startswith("REPLACE_")
           for value in (manifest.approval_reference, manifest.version, manifest.held_out_protocol)):
        raise Problem("AUTHORIZATION_REQUIRED", "A template cannot authorize an evaluation.")
    if (policy.expires_at <= datetime.now(timezone.utc) or
            policy.approval_reference != manifest.approval_reference or
            manifest.checksum not in policy.allowed_checksums or
            manifest.evaluation_checksum not in policy.allowed_evaluations or not policy.reports):
        raise Problem("AUTHORIZATION_REQUIRED", "Authorized corpus unavailable.")
    study = validation(manifest).consistency_study
    if not policy.cross_age_reports.issubset(policy.reports):
        raise Problem("AUTHORIZATION_REQUIRED","Unapproved cross-age report.")
    if study:
        for entry in study.sets:
            if (entry.report not in policy.reports or not set(entry.photos).issubset(policy.landmarks)
                    or (entry.label=="same_cross_age" and entry.report not in policy.cross_age_reports)):
                raise Problem("AUTHORIZATION_REQUIRED","Study cases are outside the approved photo set.")
    return policy


def checkpoint_identity(config):
    root = (model_root() / "weights").resolve()
    path = (root/config.file).resolve()
    if path.parent != root or not path.is_file() or path.stat().st_size > 160_000_000:
        raise Problem("MODEL_UNAVAILABLE","Missing or invalid checkpoint.")
    stat = path.stat()
    return path, stat.st_size, stat.st_mtime_ns, stat.st_ino, config.checksum


@lru_cache(maxsize=4)
def checkpoint_intact(identity):
    path, _, _, _, digest = identity
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()==digest


def load_adapter(config, device="cpu") -> ModelAdapter:
    if device != "cpu":
        raise Problem("MODEL_UNAVAILABLE","Only CPU inference is configured.")
    path = checkpoint_identity(config)[0]
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != config.checksum:
        raise Problem("CHECKSUM_FAILED","Weight validation failed.")
    if config.adapter in ADAPTERS:
        try:
            return ADAPTERS[config.adapter]().load(config, raw, device)
        except ModelError as exc:
            raise Problem(exc.code,exc.message) from exc
        except Exception as exc:
            raise Problem("MODEL_UNAVAILABLE","Cannot load the approved model.") from exc
    if config.adapter in FACTORIES:
        return TorchAdapter().load(config, raw, device)
    raise Problem("UNSUPPORTED_ADAPTER","A registered model adapter is required.")


def normalized(values, dimension):
    v = np.asarray(values, dtype=np.float32)
    norm = float(np.linalg.norm(v))
    if v.shape != (dimension,) or not np.isfinite(v).all() or not np.isfinite(norm) or norm <= 1e-8:
        raise Problem("INVALID_EMBEDDING", "Model output unavailable.")
    return v / norm


class TorchAdapter:
    def load(self, config, raw, device="cpu"):
        import torch
        from safetensors.torch import load
        if (config.preprocessing != "unaligned_resize_bilinear" or config.scaling!="channel_stats"
                or config.mean is None or config.std is None):
            raise Problem("UNVALIDATED", "Unsupported PyTorch input contract.")
        if max(config.input_size_wh) > 2048 or min(config.std) <= 0 or not np.isfinite([config.mean, config.std]).all():
            raise Problem("UNVALIDATED", "Invalid preprocessing.")
        torch.set_num_threads(1)
        self.model = FACTORIES[config.adapter](config).cpu().float()
        self.model.load_state_dict(load(raw), strict=True)
        self.model.eval()
        count = sum(p.numel() for p in self.model.parameters())
        if count != config.parameters or count > 25_000_000:
            raise Problem("UNVALIDATED", "Incompatible parameter count.")
        self.config = config
        self.calls = 0
        return self

    def describe(self):
        return self.config.model_dump(exclude={"file"})

    def health(self):
        return "LOADED" if hasattr(self, "config") else "MODEL_UNAVAILABLE"

    def embed(self, pictures, landmarks=None):
        import torch
        cfg = self.config
        if len(pictures) not in (1, 2, 3, 4):
            raise Problem("INVALID_BATCH", "Unsupported batch size.")
        batch = []
        for picture in pictures:
            rgb = picture.convert("RGB").resize(cfg.input_size_wh, Image.Resampling.BILINEAR)
            pixels = np.asarray(rgb, dtype=np.float32) / 255
            if cfg.color == "BGR":
                pixels = pixels[:, :, ::-1]
            batch.append(((pixels - cfg.mean) / cfg.std).transpose(2, 0, 1))
        with torch.inference_mode():
            result = self.model(torch.from_numpy(np.array(batch, dtype=np.float32)))
        self.calls += 1
        if not isinstance(result, torch.Tensor) or tuple(result.shape) != (len(batch), cfg.dimension) or result.dtype != torch.float32:
            raise Problem("INVALID_EMBEDDING", "Output contract failed.")
        return [normalized(row, cfg.dimension) for row in result.cpu().numpy()]


def alignment_digest(landmarks):
    return sha256(json.dumps(landmarks, allow_nan=False, separators=(",",":")).encode()).hexdigest()


def check_alignment(existing, landmarks):
    if existing.alignment_digest != alignment_digest(landmarks):
        raise Problem("REINDEX_REQUIRED", "Alignment changed. Stage a new reviewed model version.")


def compute(db, photo, model, adapter, storage, landmarks=None):
    existing = db.scalar(select(Embedding).filter_by(image_id=photo.image_id, model_version_id=model.model_version_id))
    if existing:
        check_alignment(existing, landmarks)
        return normalized(existing.embedding, model.embedding_dimension)
    until = photo.source_retention_until
    if not photo.source_storage_key or not until or core.utc_instant(until) <= core.now():
        raise Problem("SOURCE_UNAVAILABLE", "Permitted original-quality source unavailable.")
    try:
        raw = storage.read(photo.source_storage_key)
        with Image.open(BytesIO(raw), formats=["PNG"]) as im:
            if im.width * im.height > images.MAX_PIXELS or getattr(im, "is_animated", False):
                raise ValueError("Invalid source dimensions.")
            sample = im.convert("RGB")
        if not photo.pixel_digest or images.pixel_digest(sample) != photo.pixel_digest:
            raise Problem("SOURCE_MISMATCH", "Retained pixels do not match the authorized upload.")
    except (OSError, ValueError, Image.DecompressionBombError) as cause:
        error = Problem("IMAGE_PROCESSING_FAILED", "Unable to decode stored source.")
        error.image_id = photo.image_id
        raise error from cause
    try:
        vector = normalized(adapter.embed([sample], landmarks=[landmarks])[0], model.embedding_dimension)
    except ModelError as exc:
        raise Problem(exc.code,exc.message) from exc
    except Problem:
        raise
    except Exception as exc:
        raise Problem("INFERENCE_FAILED","Inference failed. Manual review required.") from exc
    db.add(Embedding(image_id=photo.image_id, model_version_id=model.model_version_id,
                     alignment_digest=alignment_digest(landmarks), embedding=vector.tolist()))
    db.flush()
    return vector


def eligible(db, allowed):
    query = (select(Report).join(Case)
             .where(Report.report_id.in_(allowed), Case.case_status.in_(ELIGIBLE),
                    Report.consent_or_authorization_recorded_at.is_not(None),
                    ~select(Audit.log_id).where(Audit.resource_id == Report.report_id,
                        Audit.resource_type == "report", Audit.action == "RETENTION_REQUEST").exists(),
                    Report.report_status.notin_(["WITHDRAWN", "CLOSED"]), Report.manual_intake.is_(False)))
    return list(db.scalars(query))


def check_photos(photos, policy):
    if not photos or any(p.validation_status != "VALID" for p in photos):
        raise Problem("EVIDENCE_UNAVAILABLE", "Valid evidence required.")
    if any(p.file_hash not in policy.landmarks for p in photos):
        raise Problem("PHOTO_AUTHORIZATION_REQUIRED","Evidence changed. Renew the study approval.")


def stored_batch(db, reports, model, policy):
    """One query per bounded block, including missing vectors so failures stay visible."""
    grouped = {r.report_id: [] for r in reports}
    rows = select(Photo, Embedding).outerjoin(Embedding, and_(
        Embedding.image_id == Photo.image_id, Embedding.model_version_id == model.model_version_id
    )).where(Photo.report_id.in_(grouped.keys()), Photo.deleted_at.is_(None))
    for photo, vector in db.execute(rows):
        grouped[photo.report_id].append((photo, vector))
    for report in reports:
        pairs = grouped[report.report_id]
        check_photos([p for p,_ in pairs], policy)
        values = []
        for photo, vector in pairs:
            if vector is None:
                raise Problem("REINDEX_REQUIRED", "Compatible vectors missing.")
            check_alignment(vector, policy.landmarks[photo.file_hash])
            values.append(normalized(vector.embedding, model.embedding_dimension))
        yield report, np.stack(values)


def vectors(db, r, model, adapter, policy, historical=False):
    if historical:
        return next(stored_batch(db, [r], model, policy))[1]
    photos = list(db.scalars(select(Photo).filter_by(report_id=r.report_id, deleted_at=None)))
    check_photos(photos, policy)
    return np.stack([compute(db,p,model,adapter,images.objects,policy.landmarks[p.file_hash]) for p in photos])



def evaluate_holdout(cfg, representations):
    study = validation(cfg)
    rule = scoring.resolve(cfg.similarity, cfg.normalize)
    counts = {"true_accepts":0, "false_accepts":0, "true_rejects":0, "false_rejects":0}
    seen = set()
    for a,b,same in study.holdout:
        x,y = str(a),str(b)
        pair = tuple(sorted((x,y)))
        if x == y or pair in seen or x not in representations or y not in representations:
            raise Problem("INVALID_HOLDOUT","Unknown, duplicate or ineligible held-out pair.")
        seen.add(pair)
        accepted = rule.qualifies(rule.compare(representations[x], representations[y]), cfg.threshold)
        counts[("true_" if same == accepted else "false_") + ("accepts" if accepted else "rejects")] += 1
    positives = counts["true_accepts"]+counts["false_rejects"]
    negatives = counts["true_rejects"]+counts["false_accepts"]
    return dict(**counts, tar=counts["true_accepts"]/positives, far=counts["false_accepts"]/negatives,
                frr=counts["false_rejects"]/positives, pairs=len(seen))


def check_version(row, cfg):
    if row and (row.preprocessing_config!=cfg.model_dump(mode="json") or row.weights_checksum!=cfg.checksum
            or row.embedding_dimension!=cfg.dimension or row.similarity_threshold!=cfg.threshold
            or row.parameter_count!=cfg.parameters or row.version!=cfg.version or row.model_name!=cfg.name):
        raise Problem("IMMUTABLE_VERSION","Model or study metadata changed. Use a new version.")


def assess_set(db, report, features, study, policy, model):
    if report.report_type=="FOUND" and len(features)==1:
        return True
    signal = consistency.assess(features,study,UUID(report.report_id) in policy.cross_age_reports)
    photo_review.research_observation(db,report,signal,model.model_version_id)
    return signal=="COHESIVE" and photo_review.cleared(report)


def stage(db, cfg, activate=False, factory=load_adapter, *, replay=False):
    if db.bind.dialect.name != "postgresql" or os.getenv("FINDKIN_VECTOR_BACKEND") != "pgvector":
        raise Problem("PGVECTOR_UNAVAILABLE","Native pgvector storage is required for activation.")
    if activate and not replay:
        raise Problem("CACHE_REPLAY_REQUIRED", "Use the reviewed evaluation and cache replay workflow.")
    serialize(db)
    policy = permission(cfg)
    allowed = {str(k) for k in policy.reports}
    config = cfg.model_dump(mode="json")
    row = db.scalar(select(Model).filter_by(model_name=cfg.name, version=cfg.version))
    check_version(row,cfg)
    artifact = factory(cfg)
    start_calls = artifact.calls
    if replay and not row:
        raise Problem("REINDEX_REQUIRED", "No versioned study cache.")
    if not row:
        row = Model(model_name=cfg.name, version=cfg.version, weights_path=cfg.file,
                    weights_checksum=cfg.checksum, preprocessing_config=config, embedding_dimension=cfg.dimension,
                    similarity_threshold=cfg.threshold, parameter_count=cfg.parameters)
        db.add(row)
        db.flush()
    corpus = eligible(db, allowed)
    if {r.report_id for r in corpus} != allowed:
        raise Problem("AUTHORIZATION_REQUIRED", "No permitted test records.")
    if replay:
        # Read back persisted database values. A cache miss must never trigger inference here.
        representations = {r.report_id:v for r,v in stored_batch(db,corpus,row,policy)}
    else:
        representations = {r.report_id:vectors(db,r,row,artifact,policy) for r in corpus}
    metrics = evaluate_holdout(cfg,representations)
    study = validation(cfg)
    hashes = {r.report_id:[p.file_hash for p in photo_review.photos(db,r)] for r in corpus}
    try:
        summary = consistency.evaluate(study.consistency_study,representations,hashes)
    except ValueError as exc:
        raise Problem("INVALID_HOLDOUT","Study photographs changed. Renew the study.") from exc
    if permission(cfg)!=policy:
        raise Problem("AUTHORIZATION_REQUIRED","Study approval changed during processing.")
    if activate:
        if metrics["tar"] < study.minimum_tar or metrics["far"] > study.maximum_far:
            raise Problem("CALIBRATION_FAILED", "Held-out results failed the reviewed release criteria.")
        db.execute(update(Model).where(Model.is_active.is_(True)).values(is_active=False))
        db.flush()
        row.validation_status = "VALIDATED"
        row.is_active, row.activated_at = True, core.now()
        db.execute(update(Pair).where(Pair.model_version_id.is_not(None),
            Pair.model_version_id != row.model_version_id, Pair.match_status.in_(("PENDING","INSUFFICIENT_EVIDENCE"))).values(match_status="SUPERSEDED"))
        for report in corpus:
            assess_set(db,report,representations[report.report_id],study.consistency_study,policy,row)
            report.processing_status = "QUEUED"
            report.processing_error_code = report.processing_lease_until = None
    audit(db, None, "ACTIVATE_MODEL" if activate else "STAGE_MODEL", "model", row.model_version_id)
    db.flush()
    return {"reports":len(corpus), "calls":artifact.calls-start_calls, "holdout":metrics, "photo_sets":summary,
            "exported_parameters":artifact.describe().get("exported_parameters"),"version":cfg.version,
            "checkpoint_sha256":cfg.checksum,"study_sha256":cfg.evaluation_checksum}


def search_scope(policy, corpus):
    """Invalidate the follow-up if approval, membership or evidence revisions change."""
    def canonical(value):
        if isinstance(value, set):
            return sorted(map(str, value))
        return str(value)
    revisions = sorted((r.report_id, r.case_id, r.review_revision, r.photo_review,
                        r.research_signal, r.signal_version_id) for r in corpus)
    raw = json.dumps([policy.model_dump(), revisions], default=canonical, sort_keys=True,
                     separators=(",", ":"), allow_nan=False)
    return sha256(raw.encode()).hexdigest()


def reviewed_gallery(report, corpus, model, policy):
    return [other for other in search.search_order(report, corpus)
            if photo_review.cleared(other) and (not other.photo_review or (
                other.research_signal == "COHESIVE" and other.signal_version_id == model.model_version_id
                and UUID(other.report_id) not in policy.cross_age_reports))]


def complete_missing_scan(report, corpus, compared):
    # A filtered-out, uncertain set is not a completed comparison.
    required = {r.report_id for r in corpus if r.case_id != report.case_id and r.report_type == "MISSING"}
    return bool(required and required.issubset(compared))


class Research:
    name = "authorized_test"
    def __init__(self,factory=load_adapter):
        self.artifact, self.version, self.factory = None, None, factory
        self.identity = None

    @staticmethod
    def score_rule(model):
        cfg = Manifest.model_validate(model.preprocessing_config)
        check_version(model, cfg)
        return scoring.resolve(cfg.similarity, cfg.normalize)

    @staticmethod
    def authorized(model):
        try:
            cfg = Manifest.model_validate(model.preprocessing_config)
            check_version(model,cfg)
            permission(cfg)
            return (checkpoint_intact(checkpoint_identity(cfg))
                    and os.getenv("FINDKIN_VECTOR_BACKEND") == "pgvector")
        except (Problem,OSError,ValueError):
            return False

    @staticmethod
    def permits(db, pair, model):
        if not Research.authorized(model):
            return False
        try:
            policy = permission(Manifest.model_validate(model.preprocessing_config))
            ids = {pair.query_report_id, pair.matched_report_id}
            if not ids.issubset({str(k) for k in policy.reports}):
                return False
            reports = eligible(db, ids)
            if len(reports) != 2:
                return False
            cached = []
            for report in reports:
                if not photo_review.cleared(report):
                    return False
                features=vectors(db,report,model,None,policy,historical=True)
                cached.append(features)
                if len(features)>1 and (report.signal_version_id!=model.model_version_id
                        or report.research_signal!="COHESIVE" or UUID(report.report_id) in policy.cross_age_reports):
                    return False
            # Recheck the persisted proposal against authorized cache entries only.
            # No source photograph or inference is needed for this read.
            rule = Research.score_rule(model)
            current = rule.compare(*cached)
            return (rule.qualifies(current, model.similarity_threshold)
                    and abs(current - pair.similarity_score) <= 1e-6)
        except (Problem, OSError, ValueError):
            return False

    @staticmethod
    def permits_followup(db, report, model, scope):
        try:
            if not Research.authorized(model):
                return False
            cfg = Manifest.model_validate(model.preprocessing_config)
            policy = permission(cfg)
            corpus = eligible(db, {str(k) for k in policy.reports})
            if report.report_id not in {r.report_id for r in corpus} or search_scope(policy, corpus) != scope:
                return False
            # A single-photo query must still have its original authorized cache entry.
            return len(vectors(db, report, model, None, policy, historical=True)) == 1
        except (Problem, OSError, ValueError):
            return False

    def review(self, db, report):
        model = db.scalar(select(Model).filter_by(is_active=True, validation_status="VALIDATED"))
        if model is None:
            raise Problem("MODEL_UNAVAILABLE", "No validated model.")
        cfg = Manifest.model_validate(model.preprocessing_config)
        policy = permission(cfg)
        check_version(model,cfg)
        if UUID(report.report_id) not in policy.reports:
            # Human review is the intended workflow outside a permitted study.
            # No gallery query, model call, search completion or follow-up request.
            audit(db, None, "MANUAL_REVIEW_ONLY", "report", report.report_id, "OUTSIDE_STUDY")
            return ReviewResult()
        identity = checkpoint_identity(cfg)
        if os.getenv("FINDKIN_VECTOR_BACKEND") != "pgvector":
            raise Problem("PGVECTOR_UNAVAILABLE","Vector storage unavailable.")
        corpus = eligible(db, {str(k) for k in policy.reports})
        if {r.report_id for r in corpus} != {str(k) for k in policy.reports}:
            raise Problem("AUTHORIZATION_REQUIRED", "An approved study report is no longer eligible.")
        if self.version != model.model_version_id or self.identity != identity:
            self.artifact = self.factory(cfg)
            self.version = model.model_version_id
            self.identity = identity
        rule = scoring.resolve(cfg.similarity, cfg.normalize)
        study = validation(cfg).consistency_study
        query = vectors(db, report, model, self.artifact, policy)
        suitable = assess_set(db,report,query,study,policy,model)
        if permission(cfg)!=policy:
            raise Problem("AUTHORIZATION_REQUIRED","Study approval changed.")
        if not suitable:
            return ReviewResult()
        ordered = reviewed_gallery(report, corpus, model, policy)
        compared = set()

        def scores():
            for start in range(0, len(ordered), 64):
                for other, reference in stored_batch(db, ordered[start:start+64], model, policy):
                    score = rule.compare(query, reference)
                    compared.add(other.report_id)
                    yield score, other

        results = search.top_cases(scores(), cfg.threshold, MAX_CANDIDATES, rule=rule)
        if permission(cfg)!=policy:
            raise Problem("AUTHORIZATION_REQUIRED","Study approval changed.")
        if (not results and report.report_type == "FOUND" and len(query) == 1
                and complete_missing_scan(report, corpus, compared)):
            return ReviewResult(empty_search=EmptySearch(self.version, search_scope(policy, corpus)))
        return ReviewResult(tuple(Reference(other, self.version, score, cfg.threshold)
                                  for score, other in results))
