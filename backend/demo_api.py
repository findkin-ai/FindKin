"""Local gallery API. It does not use a database."""
from functools import lru_cache
from pathlib import Path
from threading import Lock

import cv2
import numpy as np
import onnxruntime as ort
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from models.model_adapter.insightface import align
from models.model_adapter.registry import ModelError

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT = ROOT / "models/face-encoder.onnx"
DETECTOR = ROOT / "models/face_detection_yunet_2023mar.onnx"
SITE = ROOT / "frontend/out"
LOCK = Lock()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


class GalleryModel:
    def __init__(self):
        if not 0 < CHECKPOINT.stat().st_size <= 160_000_000:
            raise ValueError("The encoder must be a standalone ONNX file under 160 MB.")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        self.encoder = ort.InferenceSession(
            CHECKPOINT.read_bytes(), sess_options=options, providers=["CPUExecutionProvider"]
        )
        inputs, outputs = self.encoder.get_inputs(), self.encoder.get_outputs()
        if (len(inputs) != 1 or len(outputs) != 1 or
                inputs[0].type != "tensor(float)" or outputs[0].type != "tensor(float)" or
                inputs[0].shape[1:] != [3, 112, 112] or outputs[0].shape[1:] != [512]):
            raise ValueError("Incompatible face encoder.")
        self.input, self.output = inputs[0].name, outputs[0].name
        self.detector = cv2.FaceDetectorYN.create(str(DETECTOR), "", (320, 320), .85, .3, 500)
        self.embed(np.zeros((112, 112, 3), dtype=np.uint8))

    def embed(self, rgb):
        normalized = (rgb.astype(np.float32) - 127.5) / 127.5
        batch = np.ascontiguousarray(normalized.transpose(2, 0, 1)[None])
        vector = self.encoder.run([self.output], {self.input: batch})[0].reshape(-1)
        norm = float(np.linalg.norm(vector))
        if vector.size != 512 or not np.isfinite(norm) or norm < 1e-8:
            raise ValueError("Invalid embedding.")
        return (vector / norm).tolist()

    def extract(self, data):
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            return {"code": "INVALID_IMAGE"}
        height, width = frame.shape[:2]
        scale = min(1., 640 / max(height, width))
        sample = cv2.resize(frame, (max(1, round(width * scale)), max(1, round(height * scale))))
        with LOCK:
            self.detector.setInputSize((sample.shape[1], sample.shape[0]))
            _, faces = self.detector.detect(sample)
        if faces is None or len(faces) == 0:
            return {"code": "NO_USABLE_FACE"}
        if len(faces) != 1:
            return {"code": "MULTIPLE_FACES"}
        try:
            aligned = align(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), faces[0, 4:14].reshape(5, 2) / scale)
        except ModelError:
            return {"code": "NO_USABLE_FACE"}
        return {"vector": self.embed(aligned)}


@lru_cache(maxsize=1)
def load_model(signature):
    return GalleryModel()


def model():
    try:
        stat = CHECKPOINT.stat()
        return load_model((stat.st_size, stat.st_mtime_ns))
    except Exception:
        return None


@app.middleware("http")
async def local_only(request: Request, call_next):
    if (request.client is None or request.client.host not in {"127.0.0.1", "::1"} or
            request.url.hostname not in {"localhost", "127.0.0.1", "::1"}):
        return JSONResponse({"message": "Local requests only."}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/demo/status")
def status():
    return {"available": model() is not None}


@app.post("/api/demo/features")
async def features(request: Request):
    if (request.headers.get("origin") != str(request.base_url).rstrip("/") or
            request.headers.get("x-findkin") != "1"):
        raise HTTPException(403, "Open the local gallery to use this endpoint.")
    if request.headers.get("content-type") != "image/jpeg":
        raise HTTPException(415, "Use a compressed JPEG.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 20_000:
            raise HTTPException(413, "Photo exceeds the demo limit.")
        data.extend(chunk)
    if not data.startswith(bytes((255, 216, 255))):
        return {"code": "INVALID_IMAGE"}
    current = await run_in_threadpool(model)
    if current is None:
        raise HTTPException(503, "Install an authorized compatible model first.")
    return await run_in_threadpool(current.extract, bytes(data))


if SITE.is_dir():
    app.mount("/", StaticFiles(directory=SITE, html=True), name="frontend")
