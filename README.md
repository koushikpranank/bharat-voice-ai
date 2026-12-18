# Bharat Voice AI

CPU text-to-speech for platforms that need Telugu and English in the same utterance. Connect your backend to one HTTPS API for call agents, IVR prompts, accessibility playback and narrated content. Send text and a voice profile ID. Receive a WAV file or stream 8 kHz PCM phrase by phrase.

| Voice | Profile ID | Typical use |
| --- | --- | --- |
| Bhavana | `bhavana` · v3 | Brighter telephone voice at 1.05× pace |
| Promotion Reference | `promotion_reference` · v2 | Warmer telephone voice at native pace. Requires private speaker assets. |
| Srinivas | `srinivas` | Male Telugu–English speech |

Query the catalog for voices installed on your deployment. Voice Studio is the operator interface for auditioning voices, adjusting delivery and saving versioned profiles.

## Your first API request

Set `BHARAT_API_URL` and `BHARAT_API_KEY` on your backend using the endpoint and a scoped key from your service operator. The local launcher serves the API at `http://127.0.0.1:8200`.

```sh
curl --fail-with-body --silent --show-error \
  -H "Authorization: Bearer ${BHARAT_API_KEY}" \
  "${BHARAT_API_URL}/v1/profiles"
```

```sh
curl --fail --silent --show-error --max-time 30 \
  -H "Authorization: Bearer ${BHARAT_API_KEY}" \
  -H "Content-Type: application/json" \
  --data '{"profile_id":"bhavana","profile_version":3,"text":"నమస్కారం! How can I help you today?","overrides":{"audio":{"sample_rate":8000,"output_format":"wav"}}}' \
  --output greeting.wav "${BHARAT_API_URL}/v1/tts/standard"
```

Use the Python example to list voices, save a WAV or consume a live PCM stream. It uses only the standard library. [Example client](examples/voice_api.py)

```sh
python3 examples/voice_api.py
python3 examples/voice_api.py --voice bhavana --version 3 --stream \
  --text 'నమస్కారం! How can I help you today?' --output greeting.pcm
```

## Run the service

- **Local desktop.** Follow the CPU setup guide, then run `.venv/bin/python -m scripts.run_local --without-clone --api-port 8200`. Open Studio at `http://127.0.0.1:5173` and interactive API docs at `http://127.0.0.1:8200/docs`. [CPU setup](docs/CPU_VOICE_STUDIO.md)
- **Server.** Run the API gateway, relational database, rate-limiter store, private media bucket and one CPU inference worker using the Compose deployment example. Publish the gateway behind HTTPS and keep credentials on partner backends. [Deployment and onboarding](docs/VOICE_API.md)
- **Voice profiles.** Manage profiles, samples, pronunciation overrides and reviewed call learning with operator credentials. [Profile and learning runbook](docs/SPEECH_PLATFORM.md)

## Capacity and launch status

The current CPU configuration is suitable for a limited integration pilot. In a local 20-request burst, it served two requests and returned HTTP 429 to the other 18. A client queue completed all 20 with 12.78 seconds to first audio at p95. At one new mixed-voice request per second, all 20 finished with 631 ms p95 first audio and 911 MiB peak RSS for the API plus Hima worker. These figures cover TTS on the test Mac. Measure your own turn lengths, arrival pattern and infrastructure before committing to capacity.

Before paid rollout, confirm commercial rights for the exact model revision and supplied speaker assets, validate delivery through your telephony provider, and define customer quotas and support terms. The repository provides the synthesis service and scoped partner access. Billing and self-service account provisioning are handled outside it. [Hima model card](https://huggingface.co/Prahaladha/hima-tts-nano-te-ONNX) · [Integration guide](docs/VOICE_API.md)

[Changelog](docs/CHANGELOG.md) · [Operations](docs/RUNBOOK.md) · [Security](docs/SECURITY.md) · [Research](docs/MODEL_LAB.md)
