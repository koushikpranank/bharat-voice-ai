"""Rebase a transferred .env while preserving encryption and access keys."""
import argparse
import os
import shutil
from pathlib import Path, PureWindowsPath

from dotenv import dotenv_values, set_key

ROOT = Path(__file__).resolve().parents[1]
PATH_KEYS = {"MEDIA_ROOT", "WHISPER_MODEL_PATH", "STANDARD_VOICE_MODEL_PATH",
             "STANDARD_MALE_VOICE_MODEL_PATH", "STANDARD_FEMALE_VOICE_MODEL_PATH",
             "RESEARCH_ROOT", "RESEARCH_ARTIFACT_PATH"}


def local_path(value, root):
    windows = PureWindowsPath(value)
    if windows.is_absolute():
        positions = [i for i, part in enumerate(windows.parts) if part.lower() == "data"]
        if not positions:
            raise ValueError("Windows asset is outside data/; move it into the project first")
        result = root.joinpath(*windows.parts[positions[0]:]).resolve()
        if not result.is_relative_to((root/"data").resolve()):
            raise ValueError("Asset path escapes the project's data directory")
        return result.as_posix()
    return value


def prepare(env, root):
    values = dotenv_values(env)
    if not values.get("MEDIA_KEY") or not values.get("API_KEYS"):
        raise ValueError("Restore the original .env; do not generate new keys for old media")
    updates = {key:local_path(value, root) for key,value in values.items() if key in PATH_KEYS and value}
    if values.get("DATABASE_URL", "sqlite:///./data/bharat.db").startswith("sqlite"):
        updates["DATABASE_URL"] = "sqlite:///./data/bharat.db"
    updates.update(WHISPER_DEVICE="cpu", WHISPER_COMPUTE_TYPE="int8", TTS_WORKER_DEVICE="auto")
    backup = env.with_name(".env.before-mac-migration")
    if not backup.exists():
        shutil.copyfile(env, backup)
        os.chmod(backup, 0o600)
    for key,value in updates.items():
        if values.get(key) != value:
            set_key(str(env), key, value)
    os.chmod(env, 0o600)
    after = dotenv_values(env)
    for key in ("MEDIA_KEY", "API_KEYS", "TTS_WORKER_KEY", "STUDIO_API_KEY"):
        if after.get(key) != values.get(key):
            raise RuntimeError("Secret preservation check failed")
    return sorted(updates)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    keys = prepare(ROOT/".env", ROOT)
    print("Mac paths prepared; original keys preserved. Updated: "+", ".join(keys))
