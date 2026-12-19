# Local model files

Place a face encoder you are authorized to use at `models/face-encoder.onnx`.
It must be a standalone ONNX export under 160 MB with float32 RGB input
`[1, 3, 112, 112]` or a dynamic batch dimension, one float32 512-value output,
and external input normalization of `(pixel - 127.5) / 127.5`.

The Windows launcher fetches the YuNet detector from the
[OpenCV upstream repository](https://huggingface.co/opencv/face_detection_yunet)
only when a local encoder is present and the detector is missing. It checks the
download against the reviewed detector checksum before using it.

No model weights are distributed by this repository. The gallery opens
in preview mode when the encoder is absent. The prefilled research
threshold needs calibration for a different encoder or gallery protocol.
