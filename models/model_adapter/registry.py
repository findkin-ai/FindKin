"""Trusted code-only registry. A manifest cannot name an import or a script."""
from pathlib import Path
from typing import Protocol
import json
import os


class ModelError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message
        super().__init__(code)


class ModelAdapter(Protocol):
    calls: int
    def load(self, config, raw: bytes, device: str = "cpu"): ...
    def embed(self, pictures, landmarks=None): ...
    def health(self) -> str: ...
    def describe(self) -> dict: ...


def catalog():
    path = Path(os.getenv('MODEL_ROOT', Path(__file__).resolve().parents[2]/'models'))/'configs/insightface.catalog.json'
    return json.loads(path.read_text(encoding="utf-8"))


def insightface():
    from .insightface import InsightFaceOnnx
    return InsightFaceOnnx()


def institutional():
    from .insightface import InsightFaceOnnx
    return InsightFaceOnnx(institutional=True)


ADAPTERS = {
    "insightface-iresnet18-onnx": insightface,
    "institution-iresnet18-onnx": institutional,
}

# Additional reviewed PyTorch factories can be registered explicitly here.
# A factory accepts a manifest and returns exactly its inference backbone.
FACTORIES = {}
