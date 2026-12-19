"""Reviewed comparison protocols. A new protocol needs its own implementation and study."""
from dataclasses import dataclass
from math import isfinite
from typing import Callable

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from app.core import Problem


class MatchingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    threshold: float = Field(ge=-1, le=1)


def requested_threshold(root):
    try:
        return MatchingRequest.model_validate_json((root/"configs/matching.json").read_bytes()).threshold
    except (ValueError, OSError) as exc:
        raise Problem("MATCH_POLICY_INVALID", "Check the requested threshold in models/configs/matching.json.") from exc


@dataclass(frozen=True)
class Rule:
    metric: str
    label: str
    normalization: str
    aggregation: str
    higher_is_better: bool
    lower: float
    upper: float
    compare: Callable

    def qualifies(self, score, threshold):
        if any(type(x) not in (int, float) or not isfinite(x) or not self.lower <= x <= self.upper
               for x in (score, threshold)):
            return False
        return score >= threshold if self.higher_is_better else score <= threshold

    def order(self, score):
        return -score if self.higher_is_better else score

    def describe(self):
        return dict(metric=self.metric, label=self.label, normalization=self.normalization,
                    aggregation=self.aggregation, higher_is_better=self.higher_is_better)


def max_photo_cosine(query, gallery):
    """Both inputs are verified, unit-length photo rows from the same adapter version."""
    if (any(a.ndim != 2 or not a.size or not np.isfinite(a).all()
            or not np.allclose(np.linalg.norm(a, axis=1), 1, rtol=0, atol=1e-5)
            for a in (query, gallery)) or query.shape[1] != gallery.shape[1]):
        raise Problem("INVALID_EMBEDDING", "Incompatible comparison inputs.")
    value = float((query @ gallery.T).max())
    if not isfinite(value):
        raise Problem("INVALID_EMBEDDING", "Comparison unavailable.")
    return min(1.0, max(-1.0, value))


# InsightFace MFR defines cosine, independently of the ONNX feature graph.
# Best cross-photo aggregation is separately bound by the approved calibration.
MFR = Rule("cosine", "Cosine similarity", "l2", "max_photo_cosine", True, -1.0, 1.0, max_photo_cosine)
PROTOCOLS = {(MFR.metric, MFR.normalization): MFR}


def resolve(metric, normalization):
    rule = PROTOCOLS.get((metric, normalization))
    if rule is None:
        raise Problem("METRIC_UNSUPPORTED", "A reviewed comparison protocol is required.")
    return rule


def calibrated_rule(cfg, study, root):
    rule = resolve(cfg.similarity, cfg.normalize)
    if (study.aggregation != rule.aggregation or study.threshold != cfg.threshold
            or requested_threshold(root) != cfg.threshold):
        raise Problem("CALIBRATION_MISMATCH", "The requested threshold and metric must match the reviewed study.")
    return rule
