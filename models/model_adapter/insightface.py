"""InsightFace IResNet-18 ArcFace ONNX export adapter. No training or model downloads."""
from collections import Counter
from math import prod

import cv2
import numpy as np

from .registry import ModelError

TEMPLATE = np.asarray([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
                       [41.5493, 92.3655], [70.7299, 92.2041]], dtype=np.float64)


def reference_parameters(features=512):
    """Scalar parameter count derived from the published pre-ONNX IResNet topology."""
    channels = 64
    total = 3 * 3 * 3 * channels + 2 * channels + channels
    for width in (64, 128, 256, 512):
        for block in range(2):
            total += 2 * channels + 9 * channels * width + 2 * width + width
            total += 9 * width * width + 2 * width
            if block == 0:
                total += channels * width + 2 * width
            channels = width
    return total + 2*channels + 49*channels*features + features + 2*features


def align(rgb, points):
    """Five post-orientation pixel coordinates supplied by the authorized study."""
    src = np.asarray(points, dtype=np.float64)
    if (src.shape != (5,2) or not np.isfinite(src).all() or (src < 0).any()
            or (src >= np.array([rgb.shape[1], rgb.shape[0]])).any()):
        raise ModelError("LANDMARKS_REQUIRED", "Reviewed five-point facial landmarks are required.")
    center = src.mean(axis=0)
    source = src-center
    if np.linalg.matrix_rank(source) < 2 or src[0,0] >= src[1,0]:
        raise ModelError("LANDMARKS_INVALID", "Check landmark order and source orientation.")
    target = TEMPLATE-TEMPLATE.mean(axis=0)
    u, singular, vt = np.linalg.svd(source.T @ target)
    flip = np.array([1, np.sign(np.linalg.det(u @ vt))])
    linear = (u @ np.diag(flip) @ vt) * ((singular @ flip) / (source**2).sum())
    shift = TEMPLATE.mean(axis=0) - center @ linear
    matrix = np.column_stack((linear.T, shift))
    return cv2.warpAffine(rgb, matrix, (112,112), flags=cv2.INTER_LINEAR, borderValue=0)


def exported_parameters(graph, weights):
    """Count unique learned tensors in supported inference ops. Skip BN running statistics."""
    indexes={"Conv":(1,2),"PRelu":(1,),"Gemm":(1,2),"MatMul":(1,),"BatchNormalization":(1,2)}
    transparent={node.output[0]:node.input[0] for node in graph.node if node.op_type in ("Identity","Transpose")}
    names=set()
    for node in graph.node:
        for position in indexes.get(node.op_type,()):
            if len(node.input)<=position or not node.input[position]:
                continue
            name=node.input[position]
            while name in transparent:
                name=transparent[name]
            if name not in weights or weights[name].data_type!=1:
                raise ModelError("UNCOUNTED_WEIGHTS","A required float32 parameter tensor was not resolved.")
            names.add(name)
    return sum(prod(weights[name].dims) for name in names)


def inspect_graph(raw):
    import onnx
    if not (1_000_000 < len(raw) <= 160_000_000):
        raise ModelError("INVALID_CHECKPOINT", "File outside permitted model size.")
    model = onnx.load_model_from_string(raw)
    graph = model.graph
    if (model.functions or graph.sparse_initializer or any(node.domain not in ("", "ai.onnx") for node in graph.node)
            or any(t.external_data or t.data_location == onnx.TensorProto.EXTERNAL for t in graph.initializer)):
        raise ModelError("UNSUPPORTED_GRAPH", "Only standalone standard ONNX graphs are accepted.")
    onnx.checker.check_model(model)
    weights = {v.name: v for v in graph.initializer}
    inputs = [v for v in graph.input if v.name not in weights]
    shape = lambda item: [int(d.dim_value) for d in item.type.tensor_type.shape.dim]
    if (len(inputs)!=1 or len(graph.output)!=1 or shape(inputs[0])[1:] != [3,112,112]
            or shape(graph.output[0])[1:] != [512]
            or any(item.type.tensor_type.elem_type != onnx.TensorProto.FLOAT for item in [inputs[0],graph.output[0]])):
        raise ModelError("MODEL_CONTRACT", "Expected one NCHW RGB input and one 512-element output.")
    convs = Counter()
    count = Counter(n.op_type for n in graph.node)
    expected = Counter({(64,3,3,3):1})
    c = 64
    for width in (64,128,256,512):
        expected[width,c,1,1] += 1
        expected[width,c,3,3] += 1
        expected[width,width,3,3] += 3
        c = width
    for node in graph.node:
        if node.op_type == "Conv":
            if node.input[1] not in weights:
                raise ModelError("MODEL_CONTRACT","Expected constant convolution weights.")
            convs[tuple(weights[node.input[1]].dims)] += 1
    dense = any(tuple(t.dims) in ((512,25088),(25088,512)) for t in weights.values())
    if convs != expected or count["PRelu"] != 9 or count["Add"] < 8 or not dense:
        raise ModelError("BACKBONE_MISMATCH", "The graph is incompatible with the IResNet-18 adapter.")
    # Frozen graph initializers include non-trainable buffers. Do not call these a training parameter count.
    exported = exported_parameters(graph,weights)
    floats = sum(prod(t.dims) for t in weights.values() if t.data_type == onnx.TensorProto.FLOAT)
    if not 0 < exported <= 25_000_000 or floats > 25_000_000 or any(t.data_type == onnx.TensorProto.FLOAT16 for t in weights.values()):
        raise ModelError("MODEL_LIMIT", "Check model size and dtype.")
    early = {n.op_type for n in graph.node[:8]}
    if ("Sub" in early) != ("Mul" in early):
        raise ModelError("UNKNOWN_TRANSFORM","Review graph input scaling.")
    internal = {"Sub","Mul"} <= early
    return dict(input_shape=shape(inputs[0]), output_shape=shape(graph.output[0]),
                graph_float_initializers=floats, exported_parameters=exported, backbone_parameters=reference_parameters(),
                scaling="in_graph" if internal else "external_127_5")


class InsightFaceOnnx:
    def __init__(self, institutional=False):
        self.institutional = institutional

    def load(self, config, raw, device="cpu"):
        import onnxruntime as ort
        from .registry import catalog
        info = inspect_graph(raw)
        if self.institutional:
            if (config.dataset in catalog() or not config.provenance.startswith("institution-export:")
                    or not config.provenance.removeprefix("institution-export:").strip()):
                raise ModelError("PROVENANCE_REQUIRED","Provide the institution's reviewed export record.")
        else:
            source = catalog().get(config.dataset)
            if not source or config.provenance != source["url"] or config.license != "non-commercial research only":
                raise ModelError("PROVENANCE_REQUIRED","Only the listed research exports are supported.")
        expected_parameters = info["backbone_parameters"]
        # M04 reports learned tensors in the exported graph, excluding folded BN parameters.
        if self.institutional and config.checksum == "a95d3ad78f97edac9607fe5ffee7c046671eabc841369d0161686c5d994e0a96":
            from hashlib import sha256
            if sha256(raw).hexdigest() != config.checksum or info["exported_parameters"] != 24020736:
                raise ModelError("MODEL_CONTRACT", "Unexpected M04 export.")
            expected_parameters = info["exported_parameters"]
        if (device != "cpu" or config.parameters != expected_parameters or config.dimension != 512
                or tuple(config.input_size_wh) != (112,112) or config.color != "RGB"
                or config.preprocessing != "insightface_five_point" or config.scaling != info["scaling"]
                or config.mean is not None or config.std is not None):
            raise ModelError("MODEL_CONTRACT","Manifest and checkpoint must agree.")
        session = ort.SessionOptions()
        session.intra_op_num_threads = session.inter_op_num_threads = 1
        session.log_severity_level = 3
        self.session = ort.InferenceSession(raw, sess_options=session, providers=["CPUExecutionProvider"])
        self.info, self.config, self.calls = info, config, 0
        return self

    def describe(self):
        return self.info.copy()

    def health(self):
        return "LOADED" if hasattr(self,"session") else "MODEL_UNAVAILABLE"

    def check_runtime(self):
        """One operator diagnostic on the frozen graph. Never produce a case feature."""
        try:
            width, height = self.config.input_size_wh
            inputs = {self.session.get_inputs()[0].name:np.zeros((1,3,height,width), dtype=np.float32)}
            output, = self.session.run(None, inputs)
            valid = (output.shape == (1,self.config.dimension) and output.dtype == np.float32
                     and np.isfinite(output).all() and np.linalg.norm(output) > 1e-8)
            del output
        except Exception as exc:
            raise ModelError("INFERENCE_FAILED", "The ONNX execution check failed.") from exc
        if not valid:
            raise ModelError("INVALID_EMBEDDING", "Unexpected runtime output contract.")
        return dict(provider=self.session.get_providers()[0], input="zero_tensor",
                    finite=True, shape=[1,self.config.dimension], dtype="float32", executions=1)

    def embed(self, pictures, landmarks=None):
        if not 1 <= len(pictures) <= 4 or not landmarks or len(landmarks) != len(pictures):
            raise ModelError("LANDMARKS_REQUIRED", "Every input requires approved landmarks.")
        output=[]
        for picture, points in zip(pictures, landmarks):
            aligned = align(np.asarray(picture.convert("RGB")), points).astype(np.float32)
            if self.info["scaling"]=="external_127_5":
                aligned = (aligned - np.float32(127.5)) / np.float32(127.5)
            tensor = np.ascontiguousarray(aligned.transpose(2,0,1)[None])
            try:
                self.calls += 1
                value = self.session.run(None, {self.session.get_inputs()[0].name:tensor})[0]
            except Exception as error:
                raise ModelError("INFERENCE_FAILED","Inference failed. Review model and runtime.") from error
            if value.shape != (1,self.config.dimension) or value.dtype != np.float32 or not np.isfinite(value).all():
                raise ModelError("INVALID_EMBEDDING","Output contract failed.")
            output.append(value[0])
        return output
