"""Read-only readiness. The website never waits for the inspection runtime to load."""
import time
from threading import Lock
from sqlalchemy import select
from app import core, matching
from app.database.schema import Model

_lock = Lock()


def readiness(db):
    result = dict(downloaded=False,loaded=False,validated=False,active=False,
                  message="No checkpoint is available. Manual review is available.")
    row = db.scalar(select(Model).filter_by(is_active=True))
    if core.mode=="operational":
        from app.operational import readiness as live_status
        return live_status(row)
    if not core.research_enabled:
        return result
    try:
        from research import scoring, study
        from research.model_adapter import inspection as registry
        from research.model_adapter.runtime import model_root
        result["limit"] = matching.MAX_CANDIDATES
        from research.model_adapter.runtime import Manifest, check_version, checkpoint_identity
        with _lock:
            if row:
                cfg = Manifest.model_validate(row.preprocessing_config)
                check_version(row,cfg)
                identity = checkpoint_identity(cfg)
                result.update(downloaded=True,name=f"{cfg.name} {cfg.version}",dimension=cfg.dimension)
                engine = registry.load_registered(identity, cfg.model_dump_json())
                result.update(loaded=engine.health()=="LOADED",
                              parameters=engine.describe().get("exported_parameters",cfg.parameters))
                result["validated"] = bool(result["loaded"] and row.validation_status=="VALIDATED")
                result.update(scoring=scoring.resolve(cfg.similarity, cfg.normalize).describe(),
                              registered_threshold=cfg.threshold)
                pulse = core.root / "pulse"
                ready = pulse.is_file() and 0<=time.time()-pulse.stat().st_mtime<90
                result["active"] = bool(result["validated"] and ready and matching.available(row))
                result["message"] = ("Matching is limited to the current authorized study." if result["active"] else
                    "Matching is unavailable. Check the worker, model version, authorization and calibration.")
            else:
                identity = registry.candidate_identity()
                result.update(downloaded=True)
                contract, graph, engine = registry.inspect_candidate(identity)
                result.update(scoring=scoring.resolve(contract["similarity"], contract["normalize"]).describe(),
                              missing_inputs=study.package_issues(model_root()/"configs/approved.json"))
                from research.configuration import request_matches
                result["pending_request"] = request_matches(contract)
                if result["pending_request"]:
                    result["message"] = ("Case matching requested. FindKin will recheck authorization and calibration "
                                         "at launch. Manual review is available.")
                result.update(loaded=engine.health()=="LOADED",name=contract["dataset"]+" / "+contract["adapter"],
                    dimension=contract["dimension"],parameters=graph["exported_parameters"],
                    provenance="Catalog and local checksum match. Publisher signature or independent checksum unconfirmed.")
                if not result["pending_request"]:
                    result["message"] = "No validated checkpoint is active. Independent approval and calibration are required. Manual review is available."
            result["requested_threshold"] = scoring.requested_threshold(model_root())
            if row and result["requested_threshold"] != cfg.threshold:
                result.update(active=False, message="Requested threshold differs from the registered study. Recalibration and a new reviewed version are required.")
    except Exception as exc:
        result["active"] = False
        code = getattr(exc,"code",None)
        if code not in {"MODEL_UNAVAILABLE","CHECKSUM_FAILED","MODEL_CONTRACT","BACKBONE_MISMATCH",
                        "IMMUTABLE_VERSION","PROVENANCE_REQUIRED","UNSUPPORTED_ADAPTER",
                        "METRIC_UNSUPPORTED","MATCH_POLICY_INVALID"}:
            code = "INSPECTION_FAILED"
        result["message"] = code + ". Check the local file, runtime and review record. Manual review is available."
    return result
