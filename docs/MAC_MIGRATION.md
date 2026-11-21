# Move this project and conversation to Apple silicon

Prepared on 21 November 2026. The destination is an Apple-silicon Mac with Codex installed and signed into the same account. Native Mac execution has not yet been observed from the Windows session.

## What to copy

Copy the generated **Bharat-Voice-AI-transfer.tar** and **Bharat-Voice-AI-transfer.tar.sha256** from the ignored `.local/mac-transfer-2026-11-21/` folder to your Mac, preferably with an external SSD. The archive is around 10 GB; a FAT32 drive cannot hold a file this large. Allow space for the archive, extracted transfer, restored project and new dependencies if all are on the Mac's internal disk (roughly 35–40 GB free is a practical allowance).

The private archive includes all Git commits/tags in an offline `project.bundle`, the database, encrypted media, original `.env`, stock/ASR/LLM/reference model weights, research checkpoints/corpora and useful local diagnostic artifacts. A SQLite backup and media copy are taken together while only the project API is briefly paused; the API is restarted afterward. Encryption readability is checked without printing the key or audio contents. Cache/test folders and Windows environments are excluded because they are not reusable Mac installations.

This archive contains private credentials and recordings. Keep it off GitHub and public links. The original Windows project is retained. Copying GitHub source alone will not transfer the ignored data or encryption key.

## 1. Prepare the Mac tools

Install [Homebrew](https://brew.sh/) if needed, then in the Mac Terminal:

```bash
brew install git uv node@22 ollama
export PATH="$(brew --prefix node@22)/bin:$PATH"
```

[uv's installation documentation](https://docs.astral.sh/uv/getting-started/installation/) also provides a standalone installer. The setup helper chooses Python 3.11. Use native arm64 tools; do not copy the Windows `.venv`, `.local/gpu-venv`, `.tools` or `node_modules` directories. Official package metadata was checked for Apple-silicon Piper 1.8.0, CTranslate2 4.9.0, Torch 2.8.0 and rjieba 0.2.2 wheels. Wheel availability is not an end-to-end Mac test.

[Ollama requires macOS 14 or newer](https://docs.ollama.com/macos). The project launcher uses the restored `data/models/ollama` store. If an existing Ollama app is already serving on port 11434 with a different store, quit that app before starting this project launcher, or deliberately configure/download the pinned model into that existing server. Do not run duplicate servers.

## 2. Verify and extract the private transfer

After copying both files into Downloads:

```bash
cd "$HOME/Downloads"
shasum -a 256 -c Bharat-Voice-AI-transfer.tar.sha256
tar -xf Bharat-Voice-AI-transfer.tar
```

Continue only if the checksum is OK. If you keep the transfer on an external drive instead, use its folder in the following command.

## 3. Restore an offline Git checkout and the private files

```bash
transfer_dir="$HOME/Downloads/Bharat-Voice-AI-transfer"
project_dir="$HOME/Projects/bharat-voice-ai"
mkdir -p "$HOME/Projects"
git clone --branch main "$transfer_dir/project.bundle" "$project_dir"
git -C "$project_dir" remote set-url origin https://github.com/koushikpranank/bharat-voice-ai.git
cd "$project_dir"
uv run --no-project --python 3.11 scripts/restore_mac_transfer.py \
  --transfer "$transfer_dir" --project "$project_dir"
```

Use a new destination: the restore helper refuses to overwrite existing data, checks copied payload bytes against their hashes and retains the original key. Offline bundle cloning needs no GitHub password; later pushes/pulls require your normal Mac GitHub authentication. An alternative is to clone the private GitHub repo after signing in, then restore the same private transfer into that fresh checkout.

The readable chat files are copied into `.local/migration/chat/`; original supplied files, when present on Windows, are under `.local/migration/original-inputs/`. `docs/PROJECT_HANDOFF.md` summarizes project decisions and unfinished work.

## 4. Rebuild native dependencies and start the app

```bash
bash scripts/setup_macos.sh
.venv/bin/python -m scripts.run_local --with-ollama --without-clone
```

Open **http://127.0.0.1:5173**. Keep this Terminal open; Ctrl+C shuts down only processes started by this command. Existing processes on the app ports are not killed. Logs go to `.local/logs/`.

The setup converts known Windows asset paths in `.env` to the restored data folder, selects CPU/int8 recognition, preserves MEDIA_KEY/API_KEYS and keeps `.env.before-mac-migration` as an ignored backup. It does not run bootstrap over an existing database without its key. The research loader can resolve Windows audio paths against the new project without changing original manifest bytes or their fingerprint. Do not reuse Windows GPU training commands/configuration as though they had been benchmarked on a Mac; training resumption and MPS training need separate validation.

First check both **Speaking voice** choices (Venkatesh male and Padmavathi female), a fresh microphone recording/transcript, the text assistant and Model lab. macOS/browser microphone permission must be granted on the Mac. Existing generated-media URLs can expire; saved voice recordings are a separate persistent resource.

## 5. Add and verify the optional reference worker

Stop the launcher with Ctrl+C, then:

```bash
bash scripts/setup_macos.sh --clone
.venv/bin/python -m scripts.run_local --with-ollama
```

The Mac environment uses `services/f5_worker/requirements-macos.txt`, not CUDA wheels. Device `auto` prefers CUDA on Windows, then MPS when available, then CPU. The [PyTorch MPS backend](https://docs.pytorch.org/docs/2.8/notes/mps.html) is the Apple GPU path. MPS/CPU use float32; the existing CUDA path stays float16. The worker reports its actual device in authenticated `/healthz` and keeps model downloads disabled while serving.

MPS inference has not been tested on this destination Mac. If an operation or memory limit fails, record the worker error, set `TTS_WORKER_DEVICE=cpu` in the local `.env` and restart the launcher for a slower diagnostic. CPU fallback does not mean a failed MPS run passed. Current reference-generated word accuracy and speaker likeness also remain unapproved, as documented before migration. Do not promise human-like cloning or emotion from this transfer.

## 6. Continue the actual live conversation

The Windows chat is **Build and publish project in phases**. With the devices connected, add the restored repository folder as a saved Codex project on the Mac. In this chat's footer on Windows, choose its run location → the Mac → review the destination/branch → **Hand off**. The destination needs a matching saved Git project. This transfers the chat and Git state; private ignored assets are restored separately above. A chat cannot invoke its own handoff through the agent tool, so use the UI or ask from another chat. See [the official Handoff instructions](https://learn.chatgpt.com/docs/remote-connections).

The readable backup is an archive of visible user/assistant messages up to snapshot time, not a native chat database or a guarantee that later messages are included. If native handoff is unavailable, open a Mac project chat and use the first prompt in `docs/PROJECT_HANDOFF.md`; provide the readable history when needed. No Codex authentication stores are copied.

## Windows export command and validation

The prepared private archive is the easiest route. To create a new snapshot later, use a new ignored output directory, the current session file and the documented snapshot helper. The exporter verifies SQLite/media readability, includes a complete Git bundle and records per-file hashes plus an archive checksum. Do not archive a live SQLite database by copying just its main file without a consistent backup.

```powershell
# Save source/documentation changes in Git first so the offline bundle includes them.
.\scripts\export_mac_transfer.ps1 -SessionFile 'ABSOLUTE_PATH_TO_THIS_CHAT_SESSION.jsonl' -OutputDirectory 'C:\Bharat Voice Ai\.local\mac-transfer-NEW'
```

All 159 Python tests, 32 frontend tests, the web build, formatting/lint, frozen lock and shell syntax checks passed on Windows. A successful Windows test suite, arm64 wheel check or shell syntax check is not a claim that the Mac setup has already run. Keep the Windows copy until the Mac smoke checks and chat handoff are confirmed.
