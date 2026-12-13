"""Local API integration against the frozen development bundle."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from fastapi.testclient import TestClient
import numpy as np
from PIL import Image
import pytest

from findkin import web


BASE = "http://127.0.0.1"


@pytest.fixture(scope="module")
def client():
    if not (web.BUNDLE / "findkin_embedding.pt").is_file():
        pytest.skip("Local frozen demo bundle is required")
    if not (web.ROOT / "data/raw/lfw/lfw_funneled").is_dir():
        pytest.skip("Authorized local LFW references are required")
    with TestClient(web.app, base_url=BASE) as test_client:
        assert test_client.get("/api/health").json()["ready"]
        yield test_client


def test_provenance_and_development_gallery(client):
    model = client.get("/api/model").json()
    assert model["checkpoint"] == sha256((web.BUNDLE / "findkin_embedding.pt").read_bytes()).hexdigest()
    assert model["checkpoint"] == web.CHECKPOINT_SHA256
    assert model["parameters"] == 159_360
    assert model["cutoff"] == 0.8194849491119385
    gallery = client.get("/api/gallery").json()
    assert len(gallery["references"]) == 80
    assert len({row["id"] for row in gallery["references"]}) == 40
    assert len(gallery["examples"]) == 8
    assert set(gallery["references"][0]) == {"row", "id", "image"}
    assert client.get("/api/gallery/80").status_code == 404
    assert client.get("/data/raw/lfw").status_code == 404


def test_inference_and_gradcam(client):
    gallery = client.get("/api/gallery").json()
    image = client.get(gallery["references"][0]["image"]).content
    result = client.post("/api/inference", content=image)
    assert result.status_code == 200, result.text
    result = result.json()
    candidates = result["candidates"]
    assert len({row["id"] for row in candidates}) == 5
    assert [row["score"] for row in candidates] == sorted((row["score"] for row in candidates), reverse=True)
    assert candidates[0]["id"] == gallery["references"][0]["id"]
    assert result["above_cutoff"]
    assert result["latency_ms"] > 0

    atlas = client.post(f'/api/explain/{candidates[0]["row"]}', content=image).json()
    assert atlas["score"] == pytest.approx(candidates[0]["score"], abs=1e-6)
    for layer in ("original", "heatmap", "overlay"):
        image_bytes = b64decode(atlas[layer].split(",", 1)[1])
        assert Image.open(BytesIO(image_bytes)).size == (144, 144)


def test_validation_rejection_and_live_robustness(client):
    gallery = client.get("/api/gallery").json()
    example = gallery["examples"][0]["id"]
    runs = [client.post(f'/api/examples/{row["id"]}/inference').json() for row in gallery["examples"]]
    assert any(not run["above_cutoff"] for run in runs)
    for run in runs:
        assert run["above_cutoff"] == (run["candidates"][0]["score"] >= run["cutoff"])
    clear = client.post(f"/api/robustness/{example}", json={}).json()
    changed = client.post(f"/api/robustness/{example}", json={
        "brightness": .35, "blur": 5, "jpeg": 35, "occlusion": .3,
    }).json()
    assert clear["expected"] == example
    assert clear["clean"]["candidates"] == clear["altered"]["candidates"]
    assert changed["clean"]["candidates"] == clear["clean"]["candidates"]
    assert changed["altered"]["candidates"] != clear["altered"]["candidates"]
    assert client.post(f"/api/robustness/{example}", json={"brightness": 3}).status_code == 422


def test_invalid_image_and_origin(client):
    assert client.post("/api/inference", content=b"bad png").status_code == 422
    assert client.post("/api/inference", content=b"x" * (web.MAX_BYTES + 1)).status_code == 413
    with BytesIO() as buffer:
        Image.fromarray(np.zeros((8, 8), dtype=np.uint8)).save(buffer, "PNG")
        assert client.post("/api/inference", content=buffer.getvalue()).status_code == 422
    assert client.get("/api/health", headers={"host": "untrusted.example"}).status_code == 403
    assert client.post("/api/inference", headers={"origin": "https://untrusted.example"}).status_code == 403


def test_saved_evidence_and_missing_bundle(client, monkeypatch, tmp_path):
    import json

    result = client.get("/api/evidence").json()
    saved = json.loads((web.ROOT / "results/lfw/tuning-v2/fresh-final.json").read_bytes())
    assert result["final"]["retrieval"] == saved["retrieval"]
    assert result["final"]["acceptance"] == saved["acceptance"]
    assert result["comparison"]["old_rank1"] == .1375
    assert len(result["ablation"]) == 5
    assert "checkpoint" not in result["final"]
    assert not any("path" in row for row in result["validation"])

    monkeypatch.setattr(web, "BUNDLE", tmp_path)
    unavailable = web.FastAPI(lifespan=web.lifespan)
    unavailable.add_api_route("/api/health", web.health)
    unavailable.add_api_route("/api/gallery", web.gallery)
    unavailable.add_api_route("/api/evidence", web.evidence)
    with TestClient(unavailable, base_url=BASE) as offline:
        assert offline.get("/api/health").json() == {
            "ready": False, "evidence_ready": True, "runtime": "Local CPU", "model": "Spatial Triplet CNN",
        }
        assert offline.get("/api/gallery").status_code == 503
        assert offline.get("/api/evidence").status_code == 200
