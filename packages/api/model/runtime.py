from pathlib import Path

import onnxruntime as ort

from .config import ModelConfig

CUDA_PROVIDER = "CUDAExecutionProvider"
CPU_PROVIDER = "CPUExecutionProvider"


def load_session(
    path: Path, cfg: ModelConfig, *, require_cuda: bool = False
) -> ort.InferenceSession:
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    providers = [CPU_PROVIDER]
    if CUDA_PROVIDER in ort.get_available_providers():
        providers.insert(0, (CUDA_PROVIDER, {"cudnn_conv_algo_search": "HEURISTIC"}))

    session = ort.InferenceSession(str(path), sess_options=options, providers=providers)
    if require_cuda:
        if CUDA_PROVIDER not in session.get_providers():
            raise RuntimeError("CUDAExecutionProvider could not be initialized.")
        session.disable_fallback()

    (input_info,) = session.get_inputs()
    (output_info,) = session.get_outputs()
    for info, name in ((input_info, "audio"), (output_info, "audio_out")):
        if (
            info.name != name
            or info.type != "tensor(float)"
            or len(info.shape) != 3
            or isinstance(info.shape[0], int)
            or list(info.shape[1:]) != [cfg.in_channels, cfg.segment_length]
        ):
            raise ValueError(
                f"Expected {name} to have float32 shape "
                f"[batch, {cfg.in_channels}, {cfg.segment_length}]; "
                "re-export the ONNX model with a dynamic batch axis."
            )
    return session
