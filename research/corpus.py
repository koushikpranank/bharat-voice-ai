"""Bounded public-corpus acquisition and leakage-aware manifests."""
import hashlib
import io
import json
import re
import zipfile
from collections import OrderedDict, defaultdict
from pathlib import Path

import httpx
import numpy as np
import soundfile as sf
import yaml

ROOT = Path(__file__).resolve().parents[1]


def registry():
    return yaml.safe_load((ROOT / "research/datasets.yaml").read_text(encoding="utf-8"))


class RangeFile(io.RawIOBase):
    """Read selected ZIP members over verified HTTP byte ranges, never the whole archive."""
    def __init__(self, client, url, budget):
        self.client, self.url, self.budget = client, url, budget
        response = client.head(url)
        response.raise_for_status()
        self.size = int(response.headers["content-length"])
        self.position = self.transferred = 0
        self.cache = OrderedDict()
        self.block = 256 * 1024

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        value = offset if whence == 0 else self.position+offset if whence == 1 else self.size+offset
        if value < 0:
            raise ValueError("Negative archive seek")
        self.position = value
        return value

    def read(self, size=-1):
        size = min(self.size-self.position, size if size >= 0 else self.size-self.position)
        if size > 8*1024*1024:
            raise ValueError("Archive requested an unexpectedly large read")
        output = bytearray()
        while size > 0:
            index = self.position // self.block
            if index not in self.cache:
                start = index*self.block
                end = min(self.size-1, start+self.block-1)
                self.cache[index] = self._fetch_range(start, end)
                if len(self.cache) > 16:
                    self.cache.popitem(last=False)
            data = self.cache[index]
            offset = self.position % self.block
            take = min(size, len(data)-offset)
            if take <= 0:
                break
            output.extend(data[offset:offset+take])
            self.position += take
            size -= take
        return bytes(output)

    def _fetch_range(self, start, end):
        expected = end-start+1
        for attempt in range(3):
            if self.transferred+expected > self.budget:
                raise ValueError("Public subset download budget reached")
            try:
                with self.client.stream("GET", self.url, headers={"Range": f"bytes={start}-{end}"}) as response:
                    if response.status_code != 206 or response.headers.get("content-range", "") != f"bytes {start}-{end}/{self.size}":
                        raise ValueError("Server did not honor byte ranges; refusing a full archive download")
                    if response.headers.get("content-encoding", "identity") != "identity":
                        raise ValueError("Compressed archive ranges are unsupported")
                    payload = bytearray()
                    for chunk in response.iter_raw(chunk_size=16384):
                        self.transferred += len(chunk)
                        if len(payload)+len(chunk) > expected or self.transferred > self.budget:
                            raise ValueError("Archive range exceeded its declared size or download budget")
                        payload.extend(chunk)
                    if len(payload) != expected:
                        raise ValueError("Incomplete archive range")
                return bytes(payload)
            except httpx.TransportError:
                if attempt == 2:
                    raise


def text_digest(text):
    import unicodedata
    return hashlib.sha256(" ".join(unicodedata.normalize("NFC", text).split()).encode()).hexdigest()


def split_records(rows):
    """Speaker groups are split first; held-out text and duplicate PCM are excluded from training."""
    by_language = defaultdict(set)
    for row in rows:
        by_language[row["language_code"]].add(row["speaker_id"])
    assignments = {}
    for language, speakers in by_language.items():
        ordered = sorted(speakers, key=lambda s: hashlib.sha256(s.encode()).hexdigest())
        if len(ordered) < 3:
            raise ValueError(f"{language} needs at least three corpus speaker groups")
        assignments[ordered[0]], assignments[ordered[1]] = "validation", "test"
        assignments.update({speaker: "train" for speaker in ordered[2:]})
    heldout_text = {text_digest(r["text"]) for r in rows if assignments[r["speaker_id"]] != "train"}
    heldout_audio = {r["audio_sha256"] for r in rows if assignments[r["speaker_id"]] != "train"}
    test_text = {text_digest(r["text"]) for r in rows if assignments[r["speaker_id"]] == "test"}
    result = {"train": [], "validation": [], "test": []}
    seen = set()
    for row in rows:
        split = assignments[row["speaker_id"]]
        if split == "validation" and text_digest(row["text"]) in test_text:
            continue
        if row["audio_sha256"] in seen:
            continue
        if split == "train" and (text_digest(row["text"]) in heldout_text or row["audio_sha256"] in heldout_audio):
            continue
        seen.add(row["audio_sha256"])
        result[split].append({**row, "split": split})
    return result


def fetch_openslr(entry, destination, speakers_per_group=3, clips_per_speaker=5, budget_mb=48,
                  sample_rate=16000, max_seconds=6):
    """Fetch a small real-speech seed. Sex labels here are published archive names, not inferred traits."""
    import math

    from scipy.signal import resample_poly

    destination = Path(destination)
    folder = destination / "datasets" / entry["id"]
    folder.mkdir(parents=True, exist_ok=True)
    existing = folder / "subset.jsonl"
    specification = {"speakers_per_archive": speakers_per_group, "clips_per_speaker": clips_per_speaker,
                     "sample_rate": sample_rate, "max_seconds": max_seconds}
    receipt = folder/"subset-spec.json"
    if existing.exists() and receipt.exists() and json.loads(receipt.read_text()) == specification:
        cached = [json.loads(line) for line in existing.read_text(encoding="utf-8").splitlines() if line.strip()]
        if cached and all(Path(row["audio_path"]).is_file() for row in cached):
            print(f'{entry["id"]}: reused {len(cached)} previously verified local clips', flush=True)
            return cached, 0
    rows, network_bytes = [], 0
    base = f'https://www.openslr.org/resources/{entry["resource"]}'
    with httpx.Client(timeout=60, follow_redirects=True, headers={"Accept-Encoding": "identity"}) as client:
        for name in ["LICENSE", "about.html"]:
            response = client.get(f"{base}/{name}")
            response.raise_for_status()
            (folder / name).write_bytes(response.content)
        for group in ["female", "male"]:
            index = client.get(f"{base}/line_index_{group}.tsv")
            index.raise_for_status()
            (folder / f"line_index_{group}.tsv").write_bytes(index.content)
            grouped = defaultdict(list)
            for line in index.text.splitlines():
                parts = re.split(r"\t+", line.strip(), maxsplit=1)
                if len(parts) == 2 and re.fullmatch(r"[a-z]{3}_[0-9]+_[0-9]+", parts[0]):
                    grouped[parts[0].split("_")[1]].append(parts)
            remote = RangeFile(client, f'{base}/{entry["prefix"]}_{group}.zip', budget_mb*1024*1024//2)
            with zipfile.ZipFile(remote) as archive:
                members = {Path(info.filename).stem: info for info in archive.infolist() if info.filename.lower().endswith(".wav")}
                selected = sorted(grouped, key=lambda x: hashlib.sha256(x.encode()).hexdigest())[:speakers_per_group]
                for speaker in selected:
                    count = 0
                    candidates = sorted(grouped[speaker], key=lambda row: members[row[0]].file_size if row[0] in members else float("inf"))
                    for identifier, text in candidates:
                        info = members.get(identifier)
                        if info is None or info.file_size > 4*1024*1024:
                            continue
                        audio_folder = "audio" if sample_rate == 16000 else f"audio-{sample_rate}"
                        target = folder / audio_folder / f"{identifier}.wav"
                        source_audio = target if target.exists() else io.BytesIO(archive.read(info))
                        audio, rate = sf.read(source_audio, dtype="float32", always_2d=True)
                        duration = len(audio)/rate
                        if not .7 <= duration <= max_seconds or audio.shape[1] > 2 or not np.isfinite(audio).all():
                            continue
                        mono = audio.mean(axis=1)
                        if np.sqrt(np.mean(mono**2)) < .002 or np.mean(abs(mono) >= .995) > .01:
                            continue
                        divisor = math.gcd(rate, sample_rate)
                        samples = resample_poly(mono, sample_rate//divisor, rate//divisor)
                        target.parent.mkdir(exist_ok=True)
                        sf.write(target, samples, sample_rate, subtype="PCM_16")
                        canonical, _ = sf.read(target, dtype="int16")
                        rows.append({"id": f'{entry["id"]}:{identifier}', "dataset_id": entry["id"],
                                     "language_code": entry["languages"][0], "text": text,
                                     "speaker_id": f'{entry["id"]}:{group}:{speaker}',
                                     "speaker_id_scope": "published_filename_group_not_cross_corpus_identity",
                                     "audio_path": str(target.resolve()), "audio_sha256": hashlib.sha256(canonical.tobytes()).hexdigest(),
                                     "duration_s": round(len(samples)/sample_rate, 4), "sample_rate": sample_rate,
                                     "license": entry["license"], "source": entry["source"],
                                     "source_index_sha256": hashlib.sha256(index.content).hexdigest()})
                        count += 1
                        if count >= clips_per_speaker:
                            break
                    print(f'{entry["id"]} {group} speaker-group {speaker}: {count} clips', flush=True)
            network_bytes += remote.transferred
    (folder / "subset.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in rows), encoding="utf-8")
    receipt.write_text(json.dumps(specification, indent=2)+"\n", encoding="utf-8")
    return rows, network_bytes
