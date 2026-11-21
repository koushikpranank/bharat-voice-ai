"""Restore a trusted extracted transfer into a fresh checkout; refuse to overwrite local data."""
import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path, PurePosixPath


def restore(source, project):
    source, project = source.resolve(), project.resolve()
    manifest = json.loads((source/"transfer-manifest.json").read_text(encoding="utf-8"))
    if not (project/"pyproject.toml").is_file():
        raise ValueError("Clone project.bundle or the GitHub repository into the destination first")
    payload = [entry for entry in manifest["files"] if entry["path"].startswith("payload/")]
    for entry in payload:
        relative = PurePosixPath(entry["path"]).relative_to("payload")
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Transfer contains an unsafe path")
        destination = project.joinpath(*relative.parts)
        if not destination.resolve().is_relative_to(project) or destination.exists():
            raise ValueError("Destination already contains transfer data or a conflicting path; use a fresh clone")
    for entry in payload:
        relative = PurePosixPath(entry["path"]).relative_to("payload")
        origin = source.joinpath(*PurePosixPath(entry["path"]).parts)
        if origin.is_symlink() or not origin.resolve().is_relative_to(source):
            raise ValueError("Transfer source resolves outside its folder")
        destination = project.joinpath(*relative.parts)
        destination.parent.mkdir(parents=True,exist_ok=True)
        digest = hashlib.sha256()
        with origin.open("rb") as reader,destination.open("xb") as writer:
            while content := reader.read(1024**2):
                digest.update(content)
                writer.write(content)
        if digest.hexdigest() != entry["sha256"] or destination.stat().st_size != entry["bytes"]:
            raise ValueError("Transfer checksum mismatch; keep the backup and use a new destination for retry")
        if relative.as_posix() == ".env":
            os.chmod(destination,0o600)
    private = project/".local/migration"
    private.mkdir(parents=True,exist_ok=True)
    shutil.copytree(source/"chat",private/"chat",dirs_exist_ok=False)
    shutil.copyfile(source/"snapshot.json",private/"snapshot.json")
    original = source/"original-inputs"
    if original.is_dir():
        shutil.copytree(original,private/"original-inputs",dirs_exist_ok=False)
    print(f"Restored {len(payload)} files and the readable chat backup. Run bash scripts/setup_macos.sh next.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transfer",type=Path,required=True)
    parser.add_argument("--project",type=Path,default=Path.cwd())
    args = parser.parse_args()
    restore(args.transfer,args.project)
