"""Restricted case references only. No candidate route accepts arbitrary photos."""
from dataclasses import dataclass
from hashlib import sha256
from typing import Protocol
from sqlalchemy import select, or_

from app import core
from app.core import valid
from app.database import audit, notify
from app.database.schema import Audit, Case, Model, Pair, Report

MAX_CANDIDATES = 10
AUTOMATIC = ("authorized_test","operational")
ELIGIBLE = ("PENDING_REVIEW", "ACTIVE", "UNDER_VERIFICATION", "VERIFIED")


@dataclass(frozen=True)
class Reference:
    report: Report
    version: str | None = None
    score: float | None = None
    threshold: float | None = None


@dataclass(frozen=True)
class EmptySearch:
    """Issued only after an authorized comparison against eligible missing evidence."""
    version: str
    scope: str


@dataclass(frozen=True)
class ReviewResult:
    references: tuple[Reference, ...] = ()
    empty_search: EmptySearch | None = None

    def __iter__(self):
        return iter(self.references)


class ReviewCandidateProvider(Protocol):
    name: str

    def review(self, db, report: Report) -> ReviewResult: ...
    def permits_followup(self, db, report, model, scope: str) -> bool: ...
    def permits(self, db, pair, model) -> bool: ...
    def authorized(self, model) -> bool: ...
    def score_rule(self, model): ...


class Manual:
    name = "manual"

    def review(self, db, report):
        return ReviewResult()

    def permits_followup(self, db, report, model, scope):
        return False

    def authorized(self, model):
        return False

    def score_rule(self, model):
        return None

    def permits(self, db, pair, model):
        return False


def compose() -> ReviewCandidateProvider:
    if core.mode == "operational":
        from app.operational import Operational
        return Operational()
    if core.mode == "authorized_test":
        from research.model_adapter.runtime import Research
        return Research()
    return Manual()


def available(model):
    if core.mode not in AUTOMATIC or model is None or model.validation_status != "VALIDATED":
        return False
    return compose().authorized(model)


def followup_allowed(db, report, version, scope):
    from app.model_control import permits
    if not permits(db):
        return False
    if core.mode not in AUTOMATIC or not version or not scope:
        return False
    model = db.get(Model, version)
    return bool(model and model.is_active and model.validation_status == "VALIDATED"
                and compose().permits_followup(db, report, model, scope))


def score_rule(model):
    if (core.mode not in AUTOMATIC or model is None or not model.is_active
            or model.validation_status != "VALIDATED"):
        return None
    try:
        return compose().score_rule(model)
    except (core.Problem, ValueError, OSError):
        return None


def pending(db, ids):
    """Order by the active model's reviewed direction. Never mix model versions."""
    from app.model_control import permits
    model = db.scalar(select(Model).filter_by(is_active=True)) if core.mode in AUTOMATIC and permits(db) else None
    rule = score_rule(model)
    allowed = Pair.provider == "manual"
    ordering = []
    if rule:
        allowed = allowed | ((Pair.provider == core.mode) & (Pair.model_version_id == model.model_version_id))
        value = Pair.similarity_score
        ordering.append((value.desc() if rule.higher_is_better else value.asc()).nullslast())
    # IDs are stored in canonical order. Tie-break on the opposite report ID.
    from sqlalchemy import case
    other = case((Pair.query_report_id.in_(ids), Pair.matched_report_id), else_=Pair.query_report_id)
    return db.scalars(select(Pair).where(allowed, pair_filter(ids),
        Pair.match_status.in_(("PENDING", "INSUFFICIENT_EVIDENCE"))).order_by(
        *ordering, other, Pair.created_at, Pair.match_id))


def reviewable(db, pair):
    if pair.provider == "manual":
        return all(value is None for value in (pair.model_version_id, pair.similarity_score, pair.threshold_used))
    from app.model_control import permits
    if not permits(db):
        return False
    if pair.provider not in AUTOMATIC or core.mode != pair.provider or not pair.model_version_id:
        return False
    model = db.get(Model,pair.model_version_id)
    rule = score_rule(model)
    return bool(rule and pair.threshold_used == model.similarity_threshold
                and pair.candidate_rank is not None and 1 <= pair.candidate_rank <= MAX_CANDIDATES
                and rule.qualifies(pair.similarity_score, pair.threshold_used)
                and compose().permits(db,pair,model))


def pair_filter(ids):
    return or_(Pair.query_report_id.in_(ids), Pair.matched_report_id.in_(ids))


def record(db, report, candidate, provider, rank=None):
    valid(provider in ("manual", *AUTOMATIC), "Unsupported provider.")
    valid((provider == "manual" and candidate.version is None and candidate.score is None
           and candidate.threshold is None) or (provider in AUTOMATIC and core.mode == provider and candidate.version),
          "Invalid proposal provenance.")
    other = candidate.report
    valid(report.case_id != other.case_id, "Select two independent cases.")
    a, b = sorted([report.report_id, other.report_id])
    # Only one proposal per evidence revision and model, even if the reports are reversed.
    revisions = sorted((r.report_id,r.review_revision) for r in (report,other))
    key = sha256(repr((revisions,candidate.version or provider)).encode()).hexdigest()
    if db.scalar(select(Pair).filter_by(pair_key=key)):
        return
    pair = Pair(query_report_id=a, matched_report_id=b, pair_key=key, provider=provider,
                match_type="DUPLICATE" if report.report_type == other.report_type else "RECOVERY",
                model_version_id=candidate.version, similarity_score=candidate.score,
                threshold_used=candidate.threshold, candidate_rank=rank)
    valid(reviewable(db, pair), "This proposal is no longer eligible for review.")
    db.add(pair)
    db.flush()
    audit(db, None, "PROPOSE_LINK", "match", pair.match_id, provider)
    if provider == "operational":
        # Pair IDs are canonical. Keep the actual incoming revision for grouping and supplements.
        audit(db, None, "MATCH_SOURCE", "report", report.report_id, key)
        return pair
    from app.coordination import broadcast
    broadcast(db,report.case_id,"AUTHORITY_REVIEW_REQUIRED","Review required",
              "A potential link is ready for independent review.", pair.match_id, report.report_id)


def process(db, r, provider):
    if db.get(Case, r.case_id).case_status not in ELIGIBLE:
        return
    created = []
    seen = {r.case_id}
    result = ReviewResult()
    if not r.manual_intake:
        from app.model_control import permits
        if provider.name in AUTOMATIC and not permits(db):
            raise core.Problem("MODEL_UNAVAILABLE", "AI matching is disabled.", 409)
        if r.matching_consent and (core.mode != "operational" or provider.name != "operational"):
            raise core.Problem("MODEL_UNAVAILABLE","Authorized search is waiting for the application model.")
        result = provider.review(db, r)
        for ref in result:
            if ref.report.case_id in seen:
                continue
            pair = record(db, r, ref, provider.name, len(seen))
            if pair is not None:
                created.append((pair, ref.report))
            seen.add(ref.report.case_id)
            if len(seen) - 1 == MAX_CANDIDATES:
                break
    if created:
        announce(db, r, created)
    r.processing_status = "COMPLETED"
    r.processing_lease_until = None
    r.processing_error_code = None
    if (core.mode == provider.name and core.mode in AUTOMATIC and isinstance(result, ReviewResult)
            and not result.references and result.empty_search and r.report_type == "FOUND"):
        from app.finder_updates import offer_completion
        offer_completion(db, r, result.empty_search)


SIMILAR = "We found a similar photo. Please wait for a callback."


def announce(db, source, created):
    from app.coordination import broadcast, verified
    from app.callbacks import alert_admins
    event = created[0][0].match_id
    broadcast(db, source.case_id, "AUTHORITY_REVIEW_REQUIRED", "Possible match",
              "Compare both photo sets and contact the reporters.", event, source.report_id)
    if not db.scalar(verified().limit(1)):
        alert_admins(db, event)
    # Only an owner's own reference crosses the staff boundary, once per search.
    for report in [source, *(other for _, other in created)]:
        notify(db, report.user_id, "CASE_UPDATE", "Similar photo found", SIMILAR,
               f"similar:{event}:{report.report_id}", report=report.report_id)


def active_links(db):
    """Live, consented operational comparisons. Shared by inbox, queue and media access."""
    from sqlalchemy import false
    from app.operational import eligible
    model = db.scalar(select(Model).filter_by(is_active=True))
    stmt = select(Pair).correlate(None)
    from app.model_control import permits
    if not permits(db) or not score_rule(model):
        return stmt.where(false())
    ids = select(Report.report_id).where(*eligible()).correlate(None)
    return stmt.where(Pair.provider=="operational", Pair.model_version_id==model.model_version_id,
        Pair.threshold_used==model.similarity_threshold, Pair.similarity_score>=model.similarity_threshold,
        Pair.candidate_rank.between(1, MAX_CANDIDATES),
        Pair.match_status.in_(("PENDING", "INSUFFICIENT_EVIDENCE")),
        Pair.query_report_id.in_(ids), Pair.matched_report_id.in_(ids))


def linked_reports(db, sources=False):
    from sqlalchemy import case, func, union
    from sqlalchemy.orm import aliased
    links = active_links(db)
    if not sources:
        return union(links.with_only_columns(Pair.query_report_id), links.with_only_columns(Pair.matched_report_id))
    # Older proposals predate the source audit. Group those by the newest submission.
    a, b = aliased(Report), aliased(Report)
    fallback = case((a.created_at >= b.created_at, a.report_id), else_=b.report_id)
    return (links.select_from(Pair).join(a, a.report_id==Pair.query_report_id)
            .join(b, b.report_id==Pair.matched_report_id)
            .outerjoin(Audit, (Audit.action=="MATCH_SOURCE") & (Audit.reason_code==Pair.pair_key))
            .with_only_columns(func.coalesce(Audit.resource_id, fallback)))


def matched_cases(db, sources=False):
    return select(Report.case_id).where(Report.report_id.in_(linked_reports(db, sources))).correlate(None)


def automatic(report):
    return core.mode=="operational" and report.matching_consent and not report.manual_intake
