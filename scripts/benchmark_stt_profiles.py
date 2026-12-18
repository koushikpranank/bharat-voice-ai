"""Warm CPU ASR speed/error comparison on local reference audio; synthetic regression evidence only."""
import argparse
import gc
import json
import re
import statistics
import time
import unicodedata
from pathlib import Path

from apps.api.settings import Settings
from services.evaluation import distance
from services.providers import WhisperSTT


def normalize(text):
    value = ''.join(c if c.isspace() or unicodedata.category(c)[0] in {'L', 'M', 'N'} else ' '
                    for c in unicodedata.normalize('NFC', text).casefold())
    return ' '.join(value.split())


def score(expected, actual):
    expected, actual = normalize(expected), normalize(actual)
    latin = re.findall(r'\b[a-z]+\b', expected)
    words = set(actual.split())
    return {'character_errors': distance(expected, actual), 'reference_characters': len(expected),
            'word_errors': distance(expected.split(), actual.split()), 'reference_words': len(expected.split()),
            'english_words': len(latin), 'english_words_retained': sum(word in words for word in latin)}


class DecodeOptions:
    def __init__(self, model, options):
        self.original, self.options = model, options

    def __getattr__(self, key):
        return getattr(self.original, key)

    def transcribe(self, *args, **kwargs):
        return self.original.transcribe(*args, **{**kwargs, **self.options})


def main(args):
    settings = Settings()
    settings.whisper_min_encoder_seconds = 30
    settings.whisper_cpu_threads = args.threads
    pack = json.loads(Path('evaluations/call-agent-phrases.json').read_text())
    profiles = [('current', {}), ('complete_turn', {'max_new_tokens': 256, 'without_timestamps': True}),
                ('accuracy', {'max_new_tokens': 256, 'without_timestamps': True, 'beam_size': 3})]
    report = {'scope': 'Five synthetic bilingual/Telugu TTS recordings, not human caller or telephone accuracy approval',
              'cpu_threads': args.threads, 'results': [], 'summary': []}
    roots = [] if args.candidate_only else [('turbo', settings.whisper_model_path)]
    if args.candidate:
        roots.append(('small_candidate', str(args.candidate)))
    for label, root in roots:
        candidate = settings.model_copy(update={'whisper_model_path': root})
        decoder = WhisperSTT(candidate)
        start = time.perf_counter()
        decoder._transcribe((args.references / 'greeting.wav').read_bytes(), 'te-IN', quick=True)
        report.setdefault('warmup_seconds', {})[label] = time.perf_counter()-start
        original = decoder.model
        for profile, options in profiles:
            decoder.model = DecodeOptions(original, options)
            for item in pack:
                cpu, start = time.process_time(), time.perf_counter()
                result = decoder._transcribe((args.references / (item['id']+'.wav')).read_bytes(), 'te-IN', quick=True)
                report['results'].append({'model': label, 'profile': profile, 'id': item['id'], 'expected': item['text'],
                    'text': result.text, 'wall_seconds': time.perf_counter()-start, 'cpu_seconds': time.process_time()-cpu,
                    **score(item['text'], result.text)})
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
        del decoder, original
        gc.collect()
    for label, _ in roots:
        for profile, _ in profiles:
            cases = [r for r in report['results'] if r['model'] == label and r['profile'] == profile]
            counts = {key: sum(r[key] for r in cases) for key in ('character_errors', 'reference_characters',
                       'word_errors', 'reference_words', 'english_words', 'english_words_retained')}
            row = {'model': label, 'profile': profile, 'median_seconds': statistics.median(r['wall_seconds'] for r in cases),
                   'mean_cpu_seconds': statistics.mean(r['cpu_seconds'] for r in cases),
                   'cer': counts['character_errors']/counts['reference_characters'],
                   'wer': counts['word_errors']/counts['reference_words'],
                   'english_word_recall': counts['english_words_retained']/counts['english_words'], 'counts': counts}
            report['summary'].append(row)
            print(json.dumps(row), flush=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--candidate-only', action='store_true')
    parser.add_argument('--threads', type=int, default=6)
    parser.add_argument('--references', type=Path, default=Path('.local/voice-reference'))
    parser.add_argument('--output', type=Path, default=Path('.local/optimization-v2/stt-profiles.json'))
    main(parser.parse_args())
