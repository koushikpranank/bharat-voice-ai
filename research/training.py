"""Real-data optimization, reproducible checkpoints and honest run metadata."""
import hashlib
import json
import random
import time
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
import yaml
from torch.nn.utils.rnn import pad_sequence

from research.model import LANGUAGES, BharatFlow, encode_text, feature_extractor


def read_manifest(path):
    path = Path(path)
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for row in rows:
        if not Path(row["audio_path"]).is_absolute():
            row["audio_path"] = str((path.parent.parent/row["audio_path"]).resolve())
    return rows


class SpeechSet:
    def __init__(self, rows, config, features, mean=None, std=None):
        self.config, self.features = config, features
        self.languages = config.get("languages", LANGUAGES)
        self.cache = OrderedDict()
        self.cache_limit = config.get("feature_cache_size", 64)
        if not 1 <= self.cache_limit <= 4096:
            raise ValueError("Feature cache must contain between 1 and 4096 utterances")
        self.groups = defaultdict(list)
        self.samples = []
        for row in rows:
            info = sf.info(row["audio_path"])
            if info.samplerate != config["sample_rate"] or info.channels != 1:
                raise ValueError("Prepare mono audio at the configured sample rate first")
            if row["language_code"] not in self.languages:
                raise ValueError("Manifest language is absent from this model's configured languages")
            frames = info.frames//config["hop_length"] + (config.get("feature_kind", "legacy_htk_power") == "legacy_htk_power")
            tokens = torch.tensor(encode_text(row["text"]), dtype=torch.long)
            if frames > config["max_frames"] or len(tokens) > config["max_text_tokens"]:
                continue  # Never crop aligned target audio while keeping the full transcript.
            self.samples.append({"row": row, "text": tokens})
            self.groups[row["speaker_id"]].append(len(self.samples)-1)
        valid_groups = {key for key, indices in self.groups.items()
                        if len({self.samples[i]["row"]["audio_sha256"] for i in indices}) >= 2}
        self.eligible = [i for i,s in enumerate(self.samples) if s["row"]["speaker_id"] in valid_groups]
        if not self.eligible:
            raise ValueError("Need at least two distinct utterances per speaker group")
        self.language_groups = defaultdict(dict)
        for index in self.eligible:
            row = self.samples[index]["row"]
            self.language_groups[row["language_code"]].setdefault(row["speaker_id"], []).append(index)
        if mean is None or std is None:
            count, running_mean, moment = 0, torch.zeros(config["n_mels"], dtype=torch.float64), torch.zeros(config["n_mels"], dtype=torch.float64)
            for index in self.eligible:
                mel = self._mel(index).double()
                size, local_mean = len(mel), mel.mean(0)
                delta = local_mean-running_mean
                moment += ((mel-local_mean)**2).sum(0)+delta.square()*count*size/(count+size)
                running_mean += delta*size/(count+size)
                count += size
            self.mean = running_mean.float()
            self.std = (moment/max(1,count-1)).sqrt().clamp(min=.1).float()
        else:
            self.mean, self.std = mean, std

    def _mel(self, index):
        if index in self.cache:
            self.cache.move_to_end(index)
            return self.cache[index]
        wav, rate = sf.read(self.samples[index]["row"]["audio_path"], dtype="float32")
        if rate != self.config["sample_rate"] or wav.ndim != 1 or not np.isfinite(wav).all():
            raise ValueError("Invalid training waveform")
        with torch.no_grad():
            mel = self.features(torch.from_numpy(wav)).float()
        if len(mel) > self.config["max_frames"] or not torch.isfinite(mel).all():
            raise ValueError("Invalid or overlength training features")
        self.cache[index] = mel
        if len(self.cache) > self.cache_limit:
            self.cache.popitem(last=False)
        return mel

    def batch(self, count, speakers, device):
        selected = random.choices(self.eligible, k=count)
        if self.config.get("sampling") == "language_speaker_balanced":
            selected = []
            for _ in range(count):
                groups = self.language_groups[random.choice(list(self.language_groups))]
                selected.append(random.choice(groups[random.choice(list(groups))]))
        targets, refs, texts, languages, identities = [], [], [], [], []
        for index in selected:
            sample = self.samples[index]
            row = sample["row"]
            alternatives = [i for i in self.groups[row["speaker_id"]] if i != index
                            and self.samples[i]["row"]["audio_sha256"] != row["audio_sha256"]]
            if not alternatives:
                raise ValueError("Reference and target must be different recordings")
            reference = self._mel(random.choice(alternatives))
            # Reference crops need no transcript; target speech is always complete.
            reference = reference[:min(len(reference), 240)]
            targets.append((self._mel(index)-self.mean)/self.std)
            refs.append((reference-self.mean)/self.std)
            texts.append(sample["text"])
            languages.append(self.languages.index(row["language_code"]))
            identities.append(speakers.get(row["speaker_id"], 0))
        result = {"target": pad_sequence(targets, batch_first=True), "reference": pad_sequence(refs, batch_first=True),
                  "text": pad_sequence(texts, batch_first=True), "target_lengths": torch.tensor([len(x) for x in targets]),
                  "reference_lengths": torch.tensor([len(x) for x in refs]), "language": torch.tensor(languages),
                  "speaker": torch.tensor(identities)}
        return {key: value.to(device) for key, value in result.items()}


def train(config_path, manifest_root, output, steps_override=None, resume=None, finetune=None):
    config = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    if steps_override is not None:
        config["steps"] = steps_override
    if config["steps"] <= 0:
        raise ValueError("Training steps must be positive")
    if resume and finetune:
        raise ValueError("Choose either resume or fine-tuning")
    torch.set_num_threads(4)
    random.seed(config["seed"])
    torch.manual_seed(config["seed"])
    output = Path(output)
    if not resume and any((output/name).exists() for name in ["checkpoint.pt","run.json","history.jsonl"]):
        raise ValueError("Output already contains a run; choose a new folder or explicitly resume")
    output.mkdir(parents=True, exist_ok=True)
    device = torch.device(config["device"])
    if device.type == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA requested but unavailable; choose the local CPU configuration")
    features = feature_extractor(config)
    rows = read_manifest(Path(manifest_root)/"train.jsonl")
    train_data = SpeechSet(rows, config, features)
    validation = SpeechSet(read_manifest(Path(manifest_root)/"validation.jsonl"), config, features, train_data.mean, train_data.std)
    speaker_ids = {name: i for i,name in enumerate(sorted(train_data.groups))}
    model = BharatFlow(config, len(speaker_ids)).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=config["learning_rate"])
    start_step = 0
    source_checkpoint_hash = None
    checkpoint = None
    initialization = "random"
    if resume:
        checkpoint = torch.load(resume, map_location=device, weights_only=True)
        old_config = {k:v for k,v in checkpoint["config"].items() if k != "steps"}
        new_config = {k:v for k,v in config.items() if k != "steps"}
        if old_config != new_config or checkpoint["speaker_ids"] != speaker_ids:
            raise ValueError("Resume requires identical configuration and speaker mapping")
        model.load_state_dict(checkpoint["model"])
        optimizer.load_state_dict(checkpoint["optimizer"])
        start_step = checkpoint["step"]
        initialization = checkpoint["metadata"]["initialization"]
    elif finetune:
        checkpoint = torch.load(finetune, map_location=device, weights_only=True)
        for key, default in [("feature_kind", "legacy_htk_power"), ("sample_rate", None), ("n_fft", None),
                             ("hop_length", None), ("n_mels", None), ("languages", LANGUAGES)]:
            if checkpoint["config"].get(key, default) != config.get(key, default):
                raise ValueError("Fine-tuning cannot change feature format or language ID mapping; train a compatible checkpoint")
        state = {k:v for k,v in checkpoint["model"].items() if not k.startswith("speaker_classifier.")}
        incompatible = model.load_state_dict(state, strict=False)
        if set(incompatible.missing_keys) != {"speaker_classifier.weight","speaker_classifier.bias"} or incompatible.unexpected_keys:
            raise ValueError("Fine-tuning requires a complete compatible acoustic checkpoint")
        initialization = "fine_tune_from_local_checkpoint"
    if checkpoint:
        train_data.mean, train_data.std = checkpoint["mean"].cpu(), checkpoint["std"].cpu()
        validation.mean, validation.std = train_data.mean, train_data.std
        source_checkpoint_hash = hashlib.sha256(Path(resume or finetune).read_bytes()).hexdigest()
    if config["steps"] <= start_step:
        raise ValueError("The requested total steps must exceed the checkpoint step")
    previous_elapsed = checkpoint["metadata"].get("total_elapsed_seconds", checkpoint["metadata"].get("elapsed_seconds", 0)) if resume else 0
    started = time.perf_counter()
    manifest_hash = hashlib.sha256((Path(manifest_root)/"train.jsonl").read_bytes()).hexdigest()
    if resume and checkpoint["metadata"]["manifest_sha256"] != manifest_hash:
        raise ValueError("Resume manifest changed; use fine-tuning for a different corpus")
    if resume and "random_state" in checkpoint:
        random.setstate(checkpoint["random_state"])
        torch.set_rng_state(checkpoint["torch_rng_state"].cpu())
    metadata = {"name": config["name"], "initialization": initialization, "architecture": "reference_conditioned_flow",
                "parameter_count": sum(p.numel() for p in model.parameters()), "device": str(device),
                "language_counts": dict(Counter(s["row"]["language_code"] for s in train_data.samples)),
                "untrained_languages": [language for language in config.get("languages", LANGUAGES) if language not in {s["row"]["language_code"] for s in train_data.samples}],
                "speaker_groups": len(speaker_ids), "manifest_sha256": manifest_hash,
                "quality_status": "research_smoke_only", "deployment_ready": False, "validated_cross_language_pairs": [],
                "human_quality_scores": None, "status": "running", "steps_completed": start_step}
    metadata.update(source_checkpoint_sha256=source_checkpoint_hash,
                    feature_kind=config.get("feature_kind", "legacy_htk_power"),
                    feature_cache_limit=train_data.cache_limit, sampling=config.get("sampling", "uniform_utterance"),
                    training_data_licenses=sorted({r["license"] for r in rows}),
                    weights_distribution_review="pending_dataset_license_review")
    (output/"config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    (output/"run.json").write_text(json.dumps(metadata, indent=2)+"\n", encoding="utf-8")
    history = []
    for step in range(start_step+1, config["steps"]+1):
        model.train()
        loss, parts = model.loss(train_data.batch(config["batch_size"], speaker_ids, device))
        if not torch.isfinite(loss):
            raise ValueError("Non-finite training loss; checkpoint not promoted")
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.)
        optimizer.step()
        value = {"step": step, "loss": float(loss.detach()), **{k:float(v) for k,v in parts.items()}}
        history.append(value)
        with (output/"history.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(value)+"\n")
        if step == 1 or step % config["eval_every"] == 0 or step == config["steps"]:
            model.eval()
            with torch.no_grad():
                batch = validation.batch(config["batch_size"], speaker_ids, device)
                # Unseen validation speakers have no trained classification label:
                # report acoustic flow/duration, never the artificial class-0 loss.
                _, val_parts = model.loss(batch)
            metadata.update(steps_completed=step, last_train_loss=value["loss"],
                            validation_flow_loss=float(val_parts["flow"]),
                            validation_duration_loss=float(val_parts["duration"]),
                            elapsed_seconds=round(time.perf_counter()-started, 2),
                            total_elapsed_seconds=round(previous_elapsed+time.perf_counter()-started, 2))
            with (output/"evaluation-history.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps({"step":step,"flow":metadata["validation_flow_loss"],
                                      "duration":metadata["validation_duration_loss"]})+"\n")
            checkpoint = {"model": model.state_dict(), "optimizer": optimizer.state_dict(), "config": config,
                          "speaker_ids": speaker_ids, "mean": train_data.mean, "std": train_data.std,
                          "step": step, "metadata": metadata,
                          "random_state": random.getstate(), "torch_rng_state": torch.get_rng_state()}
            temporary = output/"checkpoint.tmp"
            torch.save(checkpoint, temporary)
            temporary.replace(output/"checkpoint.pt")
            (output/"run.json").write_text(json.dumps(metadata, indent=2)+"\n", encoding="utf-8")
            print(json.dumps(metadata), flush=True)
    first_history = json.loads((output/"history.jsonl").read_text(encoding="utf-8").splitlines()[0])
    metadata.update(status="completed_research_run", initial_train_loss=first_history["loss"])
    checkpoint["metadata"] = metadata
    torch.save(checkpoint, output/"checkpoint.tmp")
    (output/"checkpoint.tmp").replace(output/"checkpoint.pt")
    (output/"run.json").write_text(json.dumps(metadata, indent=2)+"\n", encoding="utf-8")
    return metadata
