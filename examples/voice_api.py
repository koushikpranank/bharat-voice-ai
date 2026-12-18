import argparse
import base64
import json
import os
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(path, payload=None):
    base = os.environ["BHARAT_API_URL"].rstrip("/")
    parsed = urlsplit(base)
    if not parsed.hostname or not (parsed.scheme == "https" or
                                    (parsed.scheme == "http" and parsed.hostname == "127.0.0.1")):
        raise ValueError("Use an HTTPS API URL or http://127.0.0.1 for local testing")
    headers = {"Authorization": "Bearer " + os.environ["BHARAT_API_KEY"]}
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        headers["Content-Type"] = "application/json"
    opener = urllib.request.build_opener(NoRedirect)
    return opener.open(urllib.request.Request(base + path, body, headers), timeout=30)


def write_audio(response, destination, streaming):
    if not streaming:
        audio = response.read()
        if response.headers.get_content_type() != "audio/wav" or audio[:4] != b"RIFF":
            raise ValueError("Expected a WAV response")
        destination.write(audio)
        return
    if response.headers.get_content_type() != "application/x-ndjson":
        raise ValueError("Expected an NDJSON response")
    count = 0
    for line in response:
        event = json.loads(line)
        if event["type"] == "audio":
            if event["sample_rate"] != 8000 or event["output_format"] != "pcm_s16le":
                raise ValueError("Unexpected streaming audio format")
            chunk = base64.b64decode(event["audio_base64"], validate=True)
            if not chunk or len(chunk) % 2:
                raise ValueError("Invalid PCM chunk")
            destination.write(chunk)
            count += 1
        elif event["type"] == "error":
            raise ValueError("Voice stream failed: " + event["code"])
        elif event["type"] == "done" and count:
            return
    raise ValueError("Voice stream ended without a complete response")


def main():
    parser = argparse.ArgumentParser(description="List Bharat voice profiles or generate audio")
    parser.add_argument("--voice")
    parser.add_argument("--version", type=int)
    parser.add_argument("--text")
    parser.add_argument("--stream", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.voice:
        with request("/v1/profiles") as response:
            for voice in json.load(response):
                print(voice["id"], f'v{voice["version"]}', voice["display_name"],
                      "available" if voice["available"] else "unavailable", sep=" | ")
        return
    if not args.text or not args.output:
        parser.error("--voice requires --text and --output")
    payload = {
        "profile_id": args.voice,
        "text": args.text,
        "stream": args.stream,
        "overrides": {"audio": {"sample_rate": 8000, "output_format": "pcm_s16le" if args.stream else "wav"}},
    }
    if args.version is not None:
        payload["profile_version"] = args.version
    temporary = None
    try:
        with request("/v1/tts/standard", payload) as response:
            with tempfile.NamedTemporaryFile(dir=args.output.parent, delete=False) as output:
                temporary = Path(output.name)
                write_audio(response, output, args.stream)
        temporary.replace(args.output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as exc:
        print(f"Voice API returned HTTP {exc.code} (request {exc.headers.get('X-Request-ID', 'unknown')})",
              file=sys.stderr)
        if exc.headers.get("Retry-After"):
            print(f'Retry after {exc.headers["Retry-After"]} seconds', file=sys.stderr)
        sys.exit(1)
    except (KeyError, ValueError, OSError) as exc:
        sys.exit(str(exc))
