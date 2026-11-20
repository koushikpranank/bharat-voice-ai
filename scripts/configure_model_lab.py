"""Point the local research view at a built model; never enable production synthesis."""
import argparse
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--corpus",type=Path,required=True)
parser.add_argument("--artifact",type=Path,required=True)
args = parser.parse_args()
paths = {"RESEARCH_ROOT":args.corpus.resolve(),"RESEARCH_ARTIFACT_PATH":args.artifact.resolve()}
for path in paths.values():
    if not path.is_relative_to(root/"data") or not path.is_dir():
        raise SystemExit("Select an existing corpus/artifact beneath this project's data directory")
if not (paths["RESEARCH_ARTIFACT_PATH"]/"manifest.json").is_file():
    raise SystemExit("Export the model artifact first")
env = root/".env"
if not env.is_file():
    raise SystemExit("Bootstrap the local studio before connecting its research view")
original = env.read_text(encoding="utf-8")
text = original
for key,path in paths.items():
    line = key+"="+path.relative_to(root).as_posix()
    text = re.sub(rf"(?m)^{key}=.*$",line,text) if re.search(rf"(?m)^{key}=",text) else text.rstrip()+"\n"+line+"\n"
if text != original:
    env.write_text(text,encoding="utf-8")
print("Model lab paths configured. Workspace credentials and normal voice settings were preserved.")
