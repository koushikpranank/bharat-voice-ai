# Integrate Bharat Voice AI

A partner sends text from their server and receives audio bytes for playback or forwarding to their telephone provider. The service owns voice selection, pronunciation, synthesis, audio conversion and admission control. The partner owns call state, its LLM or scripts, audio playback, and interruption handling.

## Onboard a partner

Generate a strong random key with `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'` and store it in your secret manager. Add the key to the gateway's `API_KEYS` JSON mapping. Use a separate tenant ID per customer and an actor ID per integration.

```json
{
  "<server-side-partner-key>": {
    "tenant_id": "partner-one",
    "actor_id": "call-platform",
    "role": "tts"
  }
}
```

Keep the existing operator account in the mapping. Use it to configure customer-specific profiles and samples within the appropriate tenant. The `tts` role can list and read its catalog, fetch saved samples and synthesize text by profile. Profile edits, recordings, research, learning and assistant routes require other roles. Workspace voice settings and private media are scoped by tenant. Provision the key server to server. Rotate it by adding the replacement, updating the client, then removing the old entry and restarting the gateway.

## Integration contract

| Request | Response |
| --- | --- |
| `GET /v1/profiles` | Available and unavailable voice profiles, current versions and sample URLs |
| `GET /v1/profiles/{id}?version=3` | Controls and model identity for one version |
| `GET /v1/profiles/{id}/sample?version=3` | Authenticated saved WAV when ready |
| `POST /v1/tts/standard` | Buffered WAV or PCM, or an NDJSON audio stream |

Send UTF-8 JSON with `profile_id` and `text` of 1–1,200 characters. Set `profile_version` when you want to pin delivery settings. Omitting it follows the profile's current version. Check `model_version` in the catalog when validating a rollout. The exact speaker asset must be present on the deployment. English text can appear directly inside Telugu sentences. The profile locale is `te-IN`.

**Buffered response.** Use `overrides.audio` to select 8000, 16000 or 24000 Hz and `wav` or `pcm_s16le`. The raw PCM representation is signed 16-bit little-endian mono. At 8 kHz it consumes 16,000 bytes per second. Save stable greetings on your platform and key them by text, profile version, model version and effective controls.

**Live response.** Add `"stream": true`. Read each NDJSON line as it arrives. Decode the base64 `audio_base64` on `audio` events. With PCM, enqueue decoded bytes in sequence. With WAV, decode each event as its own WAV before playback. Finish only after a `done` event. On `error` or unexpected EOF, treat the reply as interrupted. Never replay a partially heard sentence automatically. Close the HTTP stream and clear your playback buffer on hangup or barge-in.

```json
{
  "profile_id": "bhavana",
  "profile_version": 3,
  "text": "నమస్కారం! I can help you book an appointment.",
  "stream": true,
  "overrides": {"audio": {"sample_rate": 8000, "output_format": "pcm_s16le"}}
}
```

Use the bytes your carrier expects. If it requires G.711 μ-law or A-law, encode PCM once on your backend or through the carrier adapter. The optional `phone_preview` flag produces a decoded μ-law audition in an 8 kHz PCM16 WAV container.

**Failures.** Handle `401` for missing or invalid credentials, `403` for scope, `404` for missing profiles or versions, `409` for unavailable pinned assets, and `422` for invalid text, audio or streaming options. For `429`, respect `Retry-After` and set a deadline with your caller's latency budget in mind. On `503`, use a cached fallback or retry with backoff before playback starts. Upstream capacity errors can arrive as terminal events after HTTP 200. Capture `X-Request-ID` and your elapsed time in logs. Keep bearer keys and call text out of logs.

## Deploy the API with a private worker

The overlay uses the existing Docker Compose Postgres, Redis and private S3-compatible store. With the existing bootstrap settings and a separate random `REALTIME_TTS_KEY` in `.env`, provision the pinned model in `data/models/hima-bilingual`. If serving Promotion Reference, provision the authorized manifest, speaker tensor and INT8 base graphs in that model directory. Bind mounts make those files readable by the provider without adding them to the image or Git. [Model setup](CPU_VOICE_STUDIO.md) · [Reference provisioning](REFERENCE_PROMOTIONAL_VOICE.md)

```sh
docker compose -f compose.yaml -f compose.voice-api.yaml config --quiet
docker compose -f compose.yaml -f compose.voice-api.yaml up -d --build api
curl --fail http://127.0.0.1:8200/healthz
```

The overlay is for local verification or a self-managed host. For a public service, terminate HTTPS at your ingress, forward to the gateway only, disable proxy response buffering for NDJSON, and set a proxy idle timeout long enough for phrase generation. Set `ENVIRONMENT=production` and provide persistent Postgres, Redis and an existing private S3 bucket with credentials. Configure `CORS_ORIGINS` for HTTPS origins, or `[]` for backend-only access. The API container accepts the platform's `PORT` variable. Treat model paths, encryption keys and database credentials as deployment configuration.

The Compose example leaves background sample creation off. Buffered and streaming audio work independently of sample creation. If you want managed samples and reviewed learning in production, deploy the [separate background worker](SPEECH_PLATFORM.md#setup-and-rollout) with private network and media access.

Verify every installed voice through the partner key before routing calls. Monitor first audio, stream completion, overload responses, process RSS and latency per voice. Track calls separately from simultaneous synthesis requests. Keep the inference admission limit near measured worker capacity, add workers on distinct cores when measured load requires it, and retest on the hosting instance. Production needs a reproducible private asset bundle, commercial-use approval, tenant provisioning, backups, retention rules and a support process.
