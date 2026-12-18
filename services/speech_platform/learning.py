import difflib
import re
import statistics
from collections import defaultdict


def tokens(text):
    return [word.strip(".,!?;:…\"'()[]{}।") for word in text.split() if word.strip(".,!?;:…\"'()[]{}।")]


def analyze_call(payload, controls):
    live, whisper = tokens(payload["live_transcript"]), tokens(payload["whisper_transcript"])
    proposals = []
    if live and whisper:
        for operation, a, b, c, d in difflib.SequenceMatcher(None, live, whisper, autojunk=False).get_opcodes():
            if operation != "replace" or b - a > 3 or d - c > 3:
                continue
            original, candidate = " ".join(live[a:b]), " ".join(whisper[c:d])
            if not original or not candidate or len(original) > 60 or len(candidate) > 80:
                continue
            numeric = any(char.isdecimal() for char in original + candidate)
            proposals.append({"kind": "verification" if numeric else "vocabulary",
                              "patch": {} if numeric else {"vocabulary_overrides": {original: candidate}},
                              "evidence": {"live": original, "whisper": candidate,
                                           "numeric_or_date": numeric,
                                           "mixed_script": bool(re.search("[a-zA-Z]", original + candidate)) and
                                           any("\u0c00" <= char <= "\u0c7f" for char in original + candidate),
                                           "confidence": "unverified_transcript_disagreement"}})
            if len(proposals) == 10:
                break
    segments = sorted(payload["segments"], key=lambda segment: segment["start"])
    callers = [s for s in segments if s["speaker"] == "caller"]
    agents = [s for s in segments if s["speaker"] == "agent"]
    gaps = [right["start"] - left["end"] for left, right in zip(segments, segments[1:])
            if left["speaker"] == "caller" and right["speaker"] == "agent" and right["start"] >= left["end"]]
    interruptions = sum(any(agent["start"] < caller["start"] < agent["end"] for agent in agents) for caller in callers)
    agent_text = " ".join(s["text"] for s in agents)
    filler_count = sum(len(re.findall(rf"(?<!\w){re.escape(word)}(?!\w)", agent_text, re.I))
                       for word in ("um", "uh", "hmm", "అం", "హ్మ్", "అంటే"))
    metrics = {"duration_seconds": payload["call_duration"], "outcome": payload["outcome"],
               "hangup_timestamp": payload.get("hangup_timestamp"), "timing_source": "provided_speaker_segments",
               "average_caller_talk_seconds": statistics.mean(s["end"] - s["start"] for s in callers) if callers else None,
               "average_response_gap_seconds": statistics.mean(gaps) if gaps else None,
               "interruption_count": interruptions, "interruption_rate": interruptions / len(agents) if agents else None,
               "agent_filler_count": filler_count if agents else None, "pace": controls["prosody"]["pace"],
               "sentence_gap_ms": controls["pacing"]["sentence_gap_ms"],
               "breath_fillers": controls["pacing"]["breath_fillers"],
               "positive_outcome": payload["outcome"] in {"callback", "completed"}}
    return metrics, proposals


def engagement_groups(metrics):
    groups = defaultdict(list)
    for item in metrics:
        groups[(item["pace"], item["sentence_gap_ms"], item["breath_fillers"])].append(item)
    result = []
    for (pace, gap, fillers), calls in groups.items():
        result.append({"pace": pace, "sentence_gap_ms": gap, "breath_fillers": fillers, "calls": len(calls),
                       "mean_duration_seconds": statistics.mean(c["duration_seconds"] for c in calls),
                       "positive_rate": statistics.mean(c["positive_outcome"] for c in calls),
                       "opt_out_rate": statistics.mean(c["outcome"] == "opt_out" for c in calls),
                       "interpretation": "observational_correlation_not_causation"})
    return result


def engagement_proposal(metrics, controls):
    groups = [g for g in engagement_groups(metrics) if g["calls"] >= 5]
    current = next((g for g in groups if (g["pace"], g["sentence_gap_ms"], g["breath_fillers"]) == (
        controls["prosody"]["pace"], controls["pacing"]["sentence_gap_ms"], controls["pacing"]["breath_fillers"])), None)
    if not current:
        return None
    best = max(groups, key=lambda g: (g["positive_rate"], -g["opt_out_rate"], g["mean_duration_seconds"]))
    if (best["positive_rate"] <= current["positive_rate"] or best["opt_out_rate"] > current["opt_out_rate"] or
            best["mean_duration_seconds"] < current["mean_duration_seconds"] * 1.15):
        return None
    return {"kind": "pacing", "patch": {"prosody": {"pace": best["pace"]},
            "pacing": {"sentence_gap_ms": best["sentence_gap_ms"], "breath_fillers": best["breath_fillers"]}},
            "evidence": {"comparison": [current, best], "confidence": "review_required_observational_correlation"}}
