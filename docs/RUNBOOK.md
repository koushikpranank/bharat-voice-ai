# Setup and operation

## What runs today
The local React studio and FastAPI API run independently of cloned TTS. The workspace has Python 3.11, CPU faster-whisper base, and an Ollama Qwen3 1.7B development candidate. Telugu is the user's first validation language. Model installation is not language-quality approval. See `evaluations/local-smoke.json` for the actual cold-start observation.

## Windows local setup
From the project root, use Python 3.11 (3.10 is reserved for the isolated upstream IndicF5 image):

```powershell
uv venv --python 3.11
uv sync --frozen --extra dev --extra stt
.\.venv\Scripts\python.exe scripts/bootstrap.py
.\.venv\Scripts\python.exe -m alembic upgrade head
cd apps/web
npm ci
cd ../..
.\scripts\start.ps1 -WithOllama
```

If `.env` already exists, bootstrap intentionally refuses to replace it. On this prepared machine, the installed `uv.exe` is in `.tools/uv-bootstrap/bin/uv.exe`; no global Python installation was changed. To use that path, substitute it for `uv` above. Local generated data, secrets, model weights, virtual environments and logs are ignored by Git.

Open [the studio](http://127.0.0.1:5173) and [interactive API docs](http://127.0.0.1:8000/docs). In **Connection**, paste the admin credential (the key whose role is `admin`) from the `API_KEYS` JSON in `.env`. A separate reviewer key is generated for role separation. Credentials stay in tab memory; refreshing clears them. Do not post keys in chat or GitHub. This is pilot service-key authentication, not a production user identity/liveness solution.

If the API or studio is already running, do not start another copy. The start script saves only processes it launches to `.local/processes.json`; inspect those IDs and command lines before stopping them. User-facing ports bind to loopback.

## Optional public local models
Ollama must already be installed and serving on `127.0.0.1:11434`. `start.ps1 -WithOllama` stores models under `data/models/ollama`. Public baseline downloads total approximately 1.6 GB:

```powershell
.\.venv\Scripts\python.exe scripts/setup_models.py --asr --llm
.\.venv\Scripts\python.exe scripts/configure_local.py
.\.venv\Scripts\python.exe scripts/smoke_local.py
```

Restart the API after changing `.env`. The configured ASR snapshot is immutable; the Ollama model digest is checked before requests. Configuration indicators do not probe models. Text preview in **Conversation** supports recognition → text reasoning without claiming voice cloning. The small local LLM is an evaluation candidate, not a release recommendation.

## Unlocking IndicF5 (requires the user)
1. Sign in to Hugging Face, open [IndicF5](https://huggingface.co/ai4bharat/IndicF5), and review/accept its access conditions yourself. Create an appropriately scoped read token and keep it only in worker environment/secret storage as `HF_TOKEN`.
2. Review checkpoint `fb652a96e508091045890dae5bb99fe511facbcf`, custom code and source commit `13f7c4d627cc10111aea8fe9c0039462cacacdc7`. Confirm dependency/data/model license compatibility and commercial speaker rights. Reported licenses alone are not sign-off.
3. Use a separate GPU machine or isolated Python 3.10 environment compatible with upstream IndicF5. The 4 GB laptop is **not benchmarked as sufficient**. A cloud GPU is optional and has not been provisioned or charged.
4. Build the optional image with an explicit source pin:

```powershell
docker build -f infra/Dockerfile.tts --build-arg INDICF5_SOURCE_REVISION=13f7c4d627cc10111aea8fe9c0039462cacacdc7 -t bharat-tts .
```

Set worker environment `INDICF5_REVISION` to the checkpoint above, `ALLOW_REVIEWED_REMOTE_CODE=true` only after review, `WORKER_API_KEY` to a random secret of at least 32 characters, and `HF_TOKEN`. Run with NVIDIA GPU access, a private model cache, and no public port exposure. The worker listens on 9000, preloads once, serializes inference, and returns 429 when occupied. Remote workers require TLS/private networking. The image's transitive upstream model environment still needs a resolved, tested lock on the target GPU; it has not been built on this stopped Docker engine.

Set API `TTS_WORKER_URL` and matching `TTS_WORKER_KEY`, then restart. The API sends same-language references and exact transcripts. It will not switch to an unrelated voice if the worker fails. Cancellation discards delivery but does not preempt an already-running non-streaming model kernel.

## Enroll and validate Telugu first
1. Create a voice profile with an internal speaker reference.
2. Capture the actual speaker's permission with scope, retention and withdrawal terms; submit real verification evidence. The application cannot establish identity from a typed statement.
3. Have an independent reviewer inspect the evidence, then verify consent. Change to the reviewer credential under Connection, then back to the enroller/admin as needed.
4. Record clean Telugu reference audio, preferably 8–15 seconds, confirm every word of its transcript, upload and run analysis. Master WAV preserves acquisition sample rate/channels; mono reference is separate. Basic RMS fallback does not prove speech, speaker identity, or liveness. Install the `analysis` extra and set `ANALYSIS_BACKEND=full` for Silero/Librosa; validate those outputs per language.
5. Generate ten distinct held-out trial sentences per selected reference/style in the playground. Draft packs live in `evaluations/packs.json`; native review is still required. Listen and score each trial honestly with the reviewer credential. Activation requires ≥4.3 naturalness plus accepted pronunciation and identity for each selected reference. This is initial screening, not the full blind release panel.
6. Activate, synthesize an unseen sentence, then start a push-to-talk session. Playback has explicit controls. Starting a microphone turn or pressing Interrupt stops local playback and invalidates pending output. Browser-confirmed barge-in latency is not yet measured.
7. Revoke consent to deny further use and purge current originals/generated audio. Delete removes profile personal fields and consent evidence. Export before withdrawing if the speaker requests a copy. Already downloaded audio cannot be recalled.

## Benchmarking and human panels
Copy the sample JSONL manifest into an ignored `evaluations/private/` directory and replace all placeholders with permissioned cases. The sample marks permission false intentionally. Set `BHARAT_API_KEY` via the process environment, never as a CLI flag:

```powershell
python scripts/benchmark.py evaluations/private/manifest.jsonl --mode stt --all-languages
python scripts/benchmark.py evaluations/private/manifest.jsonl --mode tts --all-languages
python scripts/benchmark.py evaluations/private/manifest.jsonl --mode conversation --all-languages
python scripts/score_ratings.py evaluations/private/ratings.csv
```

The harness reports aggregate WER/CER and p50/p95 for complete requests, not first audible speech. Missing languages have null measurements and remain evidence-pending. Five-language runs fail if languages are missing or calls fail. Human scorer requires at least 30 ratings from 3 raters per locale, blinded listening, MOS ≥4.3 and word accuracy ≥98% for an initial panel pass; commercial release is always a separate decision. Add independent speaker embeddings, real-device first-audible timestamps, noise/code-switching packs, and pilot GPU load evidence before release.

## Docker pilot
Start Docker Desktop first. Ensure `.env` contains random `POSTGRES_PASSWORD` and `MINIO_ROOT_PASSWORD` (new bootstrap runs generate both; existing environments must add them). Then:

```powershell
docker compose --profile models up --build -d
```

This starts PostgreSQL, private MinIO, Redis, API, Nginx studio, and optional Ollama. Web binds to `127.0.0.1:8080`; internal databases and storage have no published ports. Local ASR/model paths mount read-only where possible. MinIO root credentials are used **only for the local development topology**; production requires a separately provisioned bucket and application identity. Redis is isolated on the Compose network; production needs ACL/TLS and network controls. This Compose configuration is development, not a production certification. Container builds and live PostgreSQL/S3 integrations are not verified while Docker is stopped.

The original MinIO binary image lookup failed. Its [official repository](https://github.com/minio/minio) is now archived and source-only; `Dockerfile.storage` builds a pinned historical source revision strictly as a local compatibility fixture. It requires an AGPL review and is not a maintained production storage recommendation. Replace it with a maintained private S3 service for deployment. The first source build may take substantial time and disk space.

## Retention, operations and recovery
- Schedule `python scripts/maintenance.py` externally every five minutes. It purges expired generated objects, clears expired session context/tickets, and retries revoked/deleted voice purges. No OS scheduler was installed automatically. Failure is an operational alert and requires retry.
- Generated playback defaults to one hour; session context expires after one hour and clears on close/disconnect. Uploads are bounded to 20 MB and decoded clips to 30 seconds. Tenant session and voice quotas plus rate limiting apply.
- `/metrics` requires a bearer credential. `infra/prometheus.yml` supplies a sample private scrape using a mounted credential file; never commit that file. Track `bharat_stage_seconds`, API errors, worker 429s, queue/admission pressure, GPU memory and cold/warm timings. No Grafana/OTel production dashboard is claimed deployed.
- Use TLS at a trusted reverse proxy, `ENVIRONMENT=production`, PostgreSQL, Redis, private S3, strong role credentials and HTTPS browser origins. Production refuses SQLite/local storage/weak credentials. Full production requirements are in `docs/SECURITY.md`.
- Back up PostgreSQL, encrypted media and the encryption key separately. Test restore before pilot. Losing the media key makes stored audio and consent evidence unreadable. Rotation/multi-key decryption needs an operational migration and is not automatic.
- Before rollback, back up data, stop ingress, inspect the migration compatibility of the earlier phase tag, and restore a tested compatible database snapshot if needed. Never blindly downgrade a live schema or destroy volumes.

## Verification commands
```powershell
uv run ruff check apps/api services packages tests scripts infra/migrations
uv run pytest -q
cd apps/web
npm ci
npm run build
```

`docs/PHASES.md` and `docs/STATUS.md` distinguish implementation snapshots from outstanding acceptance gates.
