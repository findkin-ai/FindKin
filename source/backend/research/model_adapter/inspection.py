"""Load a frozen candidate for inspection without granting research permission."""
from functools import lru_cache
from hashlib import sha256
from types import SimpleNamespace
import json
from app import core
from .registry import ADAPTERS, catalog
from .runtime import model_root, checkpoint_identity, load_adapter


def candidate_identity():
    record = core.root.parent / "candidate.json"
    if not record.is_file():
        raise core.Problem("MODEL_UNAVAILABLE","No staged checkpoint record.")
    entry = json.loads((core.root.parent / "candidate.json").read_bytes())
    dataset = entry["dataset"]
    known = catalog().get(dataset)
    if not known or entry["file"] != "iresnet18-" + dataset + ".onnx":
        raise core.Problem("PROVENANCE_REQUIRED","Review the local model catalog.")
    root = (model_root() / "weights").resolve()
    path = (root / entry["file"]).resolve()
    if path.parent != root or not path.is_file() or not 1_000_000 < path.stat().st_size <= 160_000_000:
        raise core.Problem("MODEL_UNAVAILABLE","The staged file is unavailable.")
    stat = path.stat()
    return (path,stat.st_size,stat.st_mtime_ns,stat.st_ino,entry["checksum"],dataset,known["url"],known["license"])


@lru_cache(maxsize=1)
def inspect_candidate(identity):
    from .insightface import inspect_graph
    path,_,_,_,expected,dataset,url,license_name = identity
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    if digest != expected:
        raise core.Problem("CHECKSUM_FAILED","The staged checkpoint has changed.")
    graph = inspect_graph(raw)
    adapter = "insightface-iresnet18-onnx"
    facts = dict(adapter=adapter, dataset=dataset, file=path.name, checksum=digest,
                 provenance=url, license=license_name, parameters=graph["backbone_parameters"],
                 dimension=512, input_size_wh=[112,112], color="RGB", preprocessing="insightface_five_point",
                 scaling=graph["scaling"], mean=None, std=None, dtype="float32", output="batch_embedding",
                 normalize="l2", similarity="cosine")
    model = ADAPTERS[adapter]().load(SimpleNamespace(**facts),raw)
    if model.health() != "LOADED" or model.calls:
        raise core.Problem("MODEL_UNAVAILABLE","The candidate did not load correctly.")
    return facts, graph, model


@lru_cache(maxsize=1)
def load_registered(identity, serialized):
    from .runtime import Manifest
    config = Manifest.model_validate_json(serialized)
    if checkpoint_identity(config)!=identity:
        raise core.Problem("CHECKSUM_FAILED","The checkpoint changed during inspection.")
    return load_adapter(config)
