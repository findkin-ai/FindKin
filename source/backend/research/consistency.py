"""Within-report research only. Inputs are normalized features from one authorized model version."""
from collections import Counter
from itertools import combinations
from typing import Literal
from uuid import UUID

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator


class StudySet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    report: UUID
    photos: list[str] = Field(min_length=5,max_length=11)
    label: Literal["same","mixed","same_cross_age"]


class ConsistencyStudy(BaseModel):
    model_config = ConfigDict(extra="forbid",allow_inf_nan=False)
    method: Literal["all_pairs_v1"]
    protocol: str = Field(min_length=10)
    low: float = Field(ge=-1,le=1)
    high: float = Field(ge=-1,le=1)
    sets: list[StudySet] = Field(min_length=3)

    @model_validator(mode="after")
    def check(self):
        if self.low>=self.high or len({s.report for s in self.sets})!=len(self.sets):
            raise ValueError("Require distinct sets and reviewed thresholds.")
        if {s.label for s in self.sets}!={"same","mixed","same_cross_age"}:
            raise ValueError("Cross-age, consistent and mixed sets are required.")
        for group in self.sets:
            if len(group.photos)!=len(set(group.photos)) or any(
                len(h)!=64 or any(c not in "0123456789abcdef" for c in h) for h in group.photos):
                raise ValueError("Each set must bind the exact approved photographs.")
        return self


def classify_edges(count, edges, cross_age=False):
    """Use all unordered pairs. A weak edge alone cannot single out a photograph."""
    if not 5<=count<=11 or set(edges)!=set(combinations(range(count),2)):
        return "UNCERTAIN"
    if cross_age:
        return "CROSS_AGE_REVIEW"
    if all(v=="close" for v in edges.values()):
        return "COHESIVE"
    for i in range(count):
        if all(value==("apart" if i in pair else "close") for pair,value in edges.items()):
            return "POSSIBLE_MIX"
    return "UNCERTAIN"


def assess(rows,study,cross_age=False):
    if study is None:
        return "UNCALIBRATED"
    if (rows.ndim!=2 or not 5<=len(rows)<=11 or not np.isfinite(rows).all()
            or not np.allclose(np.linalg.norm(rows,axis=1),1.0,atol=1e-5)):
        raise ValueError("A complete normalized photo set is required.")
    matrix=np.clip(rows@rows.T,-1,1)
    edges={(i,j):"close" if matrix[i,j]>=study.high else "apart" if matrix[i,j]<=study.low else "unclear"
           for i,j in combinations(range(len(rows)),2)}
    return classify_edges(len(rows),edges,cross_age)


def evaluate(study,representations,photo_hashes):
    """Measure unadjusted outcomes per stratum. Labels never decide the observed result."""
    if study is None:
        return None
    counts={label:Counter() for label in ("same","mixed","same_cross_age")}
    for entry in study.sets:
        rid=str(entry.report)
        if rid not in representations or sorted(entry.photos)!=sorted(photo_hashes.get(rid,())):
            raise ValueError("Study set changed or access expired.")
        counts[entry.label][assess(representations[rid],study)]+=1
    return {label:dict(group) for label,group in counts.items()}
