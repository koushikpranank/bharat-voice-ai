#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "Run this setup on the Mac, not Windows." >&2
  exit 1
fi
if [[ "$(uname -m)" != "arm64" ]]; then
  echo "Use native Apple-silicon Terminal, not Rosetta, for this setup." >&2
  exit 1
fi
if [[ $# -gt 1 || ( $# -eq 1 && "$1" != "--clone" ) ]]; then
  echo "Usage: bash scripts/setup_macos.sh [--clone]" >&2
  exit 1
fi
for tool in uv node npm git; do
  command -v "$tool" >/dev/null || { echo "Install $tool first; see docs/MAC_MIGRATION.md." >&2; exit 1; }
done
if [[ -d .venv && ! -x .venv/bin/python ]]; then
  echo "Move the non-Mac .venv aside; Windows environments cannot be reused." >&2
  exit 1
fi
uv sync --frozen --extra dev --extra stt --python 3.11
uv pip install --python .venv/bin/python -r services/standard_voice/requirements.txt
if [[ ! -f .env ]]; then
  if [[ -f data/bharat.db ]]; then
    echo "Restore the database's original .env before proceeding." >&2
    exit 1
  fi
  .venv/bin/python -m scripts.bootstrap
fi
.venv/bin/python -m scripts.prepare_macos
.venv/bin/python -m alembic upgrade head
(cd apps/web && npm ci && npm run build)
if [[ "${1:-}" == "--clone" ]]; then
  uv venv --python .venv/bin/python --allow-existing .local/clone-venv
  uv pip install --python .local/clone-venv/bin/python --no-deps f5-tts==1.1.22
  uv pip install --python .local/clone-venv/bin/python -r services/f5_worker/requirements-macos.txt
  .venv/bin/python -m scripts.setup_local_clone
  .venv/bin/python -m scripts.configure_local_clone
fi
echo "Start: .venv/bin/python -m scripts.run_local --with-ollama"
echo "Mac audio, microphone and optional MPS cloning still need a native smoke check."
