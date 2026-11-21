"""Resolve transferred corpus assets without changing manifest bytes or fingerprints."""
import os
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]


def manifest_audio_path(value, manifest, *, root=ROOT, windows_host=None):
    windows_host = os.name == "nt" if windows_host is None else windows_host
    windows = PureWindowsPath(value)
    if windows.is_absolute() and not windows_host:
        indexes = [index for index,part in enumerate(windows.parts) if part.lower() == "data"]
        if not indexes:
            raise ValueError("Transferred Windows audio is outside data/; restore it into the project first")
        resolved = root.joinpath(*windows.parts[indexes[0]:]).resolve()
        if not resolved.is_relative_to((root/"data").resolve()):
            raise ValueError("Manifest audio escapes the restored data directory")
        return str(resolved)
    path = Path(value)
    return str(path if path.is_absolute() else (Path(manifest).parent.parent/path).resolve())
