"""Select a native inference device without assuming NVIDIA CUDA."""
def inference_device(torch, requested="auto"):
    if requested not in {"auto", "cuda", "mps", "cpu"}:
        raise ValueError("Choose auto, cuda, mps or cpu for the reference worker")
    cuda = torch.cuda.is_available()
    mps_backend = getattr(torch.backends, "mps", None)
    mps = bool(mps_backend and mps_backend.is_available())
    if requested == "auto":
        return "cuda" if cuda else "mps" if mps else "cpu"
    if requested == "cuda" and not cuda:
        raise RuntimeError("CUDA is unavailable; use mps on Apple silicon or cpu")
    if requested == "mps" and not mps:
        raise RuntimeError("MPS is unavailable; check the Mac/PyTorch setup or use cpu")
    return requested
