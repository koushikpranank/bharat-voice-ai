"""Compare original full-utterance references with the optimized runtime, bypassing phrase changes."""
import argparse
import io
import json
import threading
from pathlib import Path

import numpy as np
import soundfile as sf

from services.realtime_tts.engine import VoiceEngine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, default=Path('data/models/hima-bilingual'))
    parser.add_argument('--references', type=Path, default=Path('.local/voice-reference'))
    parser.add_argument('--lock', type=Path, default=Path('configs/bilingual-voice-lock.json'))
    parser.add_argument('--output', type=Path, default=Path('.local/tts-pilot/voice-comparison.json'))
    args = parser.parse_args()
    engine = VoiceEngine(args.model, args.lock)
    rows = []
    for item in engine.profile['references']:
        audio = engine.render(item['text'], item['delivery'], threading.Event())
        a, _ = sf.read(args.references / (item['id'] + '.wav'))
        b, _ = sf.read(io.BytesIO(audio.wav))
        output = args.output.parent / (item['id'] + '-optimized.wav')
        output.write_bytes(audio.wav)
        rows.append({'id': item['id'], 'same_length': len(a) == len(b),
                     'original_seconds': len(a) / 24000, 'optimized_seconds': len(b) / 24000,
                     'max_sample_difference': float(np.max(np.abs(a-b))) if len(a) == len(b) else None,
                     'rms_difference': float(np.sqrt(np.mean((a-b)**2))) if len(a) == len(b) else None})
    args.output.write_text(json.dumps(rows, indent=2)+'\n')
    print(json.dumps(rows))


if __name__ == '__main__':
    main()
