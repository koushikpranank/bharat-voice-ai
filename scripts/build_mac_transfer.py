"""Build a private portable archive. Never upload secrets, data or chat history to Git."""
import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import tarfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {".cache", "__pycache__", "gpu-venv", "clone-venv", "uv-cache", "tmp", "logs"}


def visible_messages(session):
    messages = []
    with session.open(encoding="utf-8") as source:
        for line in source:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue  # The app can be appending its current turn.
            item = row.get("payload", {})
            if row.get("type") != "response_item" or item.get("type") != "message":
                continue
            role = item.get("role")
            if role not in {"user", "assistant"} or item.get("phase") in {"analysis", "summary"} or item.get("channel") in {"analysis", "summary"}:
                continue
            text = "\n".join(part.get("text", "") for part in item.get("content", [])
                             if part.get("type") in {"input_text", "output_text", "text"}).strip()
            if not text or text.startswith("<environment_context>"):
                continue
            messages.append({"timestamp":row.get("timestamp"),"role":role,"text":text})
    return messages


def snapshot(output, session):
    from cryptography.fernet import Fernet

    from apps.api.settings import Settings
    settings = Settings()
    if settings.storage_backend != "local" or not settings.database_url.startswith("sqlite"):
        raise ValueError("This exporter requires local media and SQLite; use service backups for other deployments")
    staging = output/"staging"
    staging.mkdir(parents=True,exist_ok=False)
    payload = staging/"payload"
    (payload/"data").mkdir(parents=True)
    shutil.copyfile(ROOT/".env",payload/".env")
    db_path = ROOT/"data/bharat.db"
    with sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro",uri=True) as source:
        with sqlite3.connect(payload/"data/bharat.db") as target:
            source.backup(target)
            if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Database snapshot integrity check failed")
    shutil.copytree(settings.media_root,payload/"data/media")
    cipher = Fernet(settings.media_key.encode())
    media_files = list((payload/"data/media").rglob("*"))
    for file in media_files:
        if file.is_file():
            cipher.decrypt(file.read_bytes())
    chat = staging/"chat"
    chat.mkdir()
    messages = visible_messages(session)
    (chat/"visible-messages.json").write_text(json.dumps(messages,ensure_ascii=False,indent=2),encoding="utf-8")
    header = ("# Visible conversation backup\n\nHistorical user/assistant text only, as of this snapshot. "
              "This is not a native chat restore format. Internal reasoning, system/developer messages and tool logs are excluded. "
              "Use the app's Handoff feature to continue the actual live chat.\n\n")
    (chat/"CHAT_HISTORY.md").write_text(header+"\n\n".join(
        f"## {item['role'].title()} — {item['timestamp']}\n\n{item['text']}" for item in messages)+"\n",encoding="utf-8")
    original = staging/"original-inputs"
    original.mkdir()
    for name in ["Bharat_Voice_AI_Requirements_and_Build_Plan (1).md", "eb9828a5-1e40-4824-a80b-05b0df109447.weba"]:
        path = Path.home()/"Downloads"/name
        if path.is_file():
            shutil.copy2(path, original/name)
    metadata = {"created_utc":datetime.now(timezone.utc).isoformat(),"source_project":str(ROOT),
                "thread_id":session.stem[-36:],"visible_messages":len(messages),
                "media_files_checked":sum(file.is_file() for file in media_files),
                "private":True,"mac_execution_validated":False}
    (staging/"snapshot.json").write_text(json.dumps(metadata,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(metadata),flush=True)


def candidate_files(staging):
    for file in sorted(staging.rglob("*")):
        if file.is_file():
            yield file,file.relative_to(staging).as_posix()
    for tree in [ROOT/"data",ROOT/".local"]:
        for current,directories,files in os.walk(tree):
            directories[:] = sorted(name for name in directories if name not in EXCLUDED and not name.startswith(("pytest-","mac-transfer-")))
            for name in sorted(files):
                file = Path(current)/name
                relative = file.relative_to(ROOT)
                if tree.name == "data" and (relative.parts[1] == "media" or name.startswith("bharat.db")):
                    continue  # The consistent snapshot is already included.
                if tree.name == ".local" and name in {"processes.json", "clone-process.json"}:
                    continue
                if file.is_symlink() or not file.resolve().is_relative_to(ROOT):
                    raise ValueError("External linked assets must be copied into the project before export")
                yield file,"payload/"+relative.as_posix()


class HashReader:
    def __init__(self, source):
        self.source = source
        self.digest = hashlib.sha256()

    def read(self, size=-1):
        content = self.source.read(size)
        self.digest.update(content)
        return content


def archive(output):
    staging = output/"staging"
    if not (staging/"project.bundle").is_file():
        raise ValueError("Create staging/project.bundle with git bundle create --all first")
    shutil.copyfile(ROOT/"docs/MAC_MIGRATION.md",staging/"README-FIRST.md")
    files = list(candidate_files(staging))
    total = sum(file.stat().st_size for file,_ in files)
    if shutil.disk_usage(output).free < total+1024**3:
        raise ValueError("Insufficient disk space; choose an external drive for the transfer output")
    partial = output/"Bharat-Voice-AI-transfer.tar.partial"
    if partial.exists() or (output/"Bharat-Voice-AI-transfer.tar").exists():
        raise ValueError("Transfer archive already exists; choose a new output directory")
    manifest = {"snapshot":json.loads((staging/"snapshot.json").read_text()),"files":[],"total_bytes":total}
    done = 0
    with tarfile.open(partial,"w",format=tarfile.PAX_FORMAT,copybufsize=1024**2) as target:
        for file,name in files:
            info = target.gettarinfo(str(file),arcname="Bharat-Voice-AI-transfer/"+name)
            info.mode = 0o600
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            with file.open("rb") as source:
                reader = HashReader(source)
                target.addfile(info,reader)
            manifest["files"].append({"path":name,"bytes":info.size,"sha256":reader.digest.hexdigest()})
            previous,done = done,done+info.size
            if done//(512*1024**2) > previous//(512*1024**2):
                print(f"Archived {done/1024**3:.2f} / {total/1024**3:.2f} GiB",flush=True)
        manifest_file = output/"transfer-manifest.json"
        manifest_file.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        target.add(manifest_file,arcname="Bharat-Voice-AI-transfer/transfer-manifest.json",recursive=False)
    final = output/"Bharat-Voice-AI-transfer.tar"
    partial.replace(final)
    with final.open("rb") as source:
        digest = hashlib.file_digest(source,"sha256").hexdigest()
    (output/"Bharat-Voice-AI-transfer.tar.sha256").write_text(f"{digest}  {final.name}\n",encoding="ascii")
    print(json.dumps({"archive":str(final),"bytes":final.stat().st_size,"sha256":digest,"files":len(files)}),flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--snapshot",action="store_true")
    parser.add_argument("--session",type=Path)
    args = parser.parse_args()
    if not args.output.resolve().is_relative_to(ROOT/".local"):
        raise SystemExit("This prepared exporter writes only beneath the ignored project .local/ directory")
    if args.snapshot:
        if not args.session:
            parser.error("--snapshot requires the current chat's --session file")
        snapshot(args.output,args.session)
    else:
        archive(args.output)
