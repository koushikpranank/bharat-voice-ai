"""Controlled real-model comparison: identical spoken model/pipeline, buffer all clauses vs stream them."""
import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path
from uuid import uuid4

from apps.api.settings import Settings
from services.reasoning import OllamaLLM
from services.spoken_pipeline import pipeline_events


class BufferedLLM:
    def __init__(self, llm):
        self.llm = llm

    async def stream_spoken(self, *args, **kwargs):
        events = [event async for event in self.llm.stream_spoken(*args, **kwargs)]
        for event in events:
            yield event


async def main(args):
    settings = Settings()
    llm = OllamaLLM(settings)
    cases = ['నమస్కారం, నాకు సహాయం చేస్తారా?', 'నా order గురించి సమాచారం కావాలి.',
             'Please explain how you can help me.']
    rows = []
    # Warm both the model and its shared spoken prompt; exclude this from timing summaries.
    async for _ in llm.stream_spoken(cases[0], 'te-IN', 'local'):
        pass
    for prompt in cases:
        # Warm this exact prompt for both modes so the second mode has no prefix-cache advantage.
        async for _ in llm.stream_spoken(prompt, 'te-IN', 'local'):
            pass
        for mode, provider in (('buffered', BufferedLLM(llm)), ('streamed', llm)):
            start = time.perf_counter()
            row = {'mode': mode, 'prompt': prompt, 'completed': False, 'first_audio_seconds': None, 'cached_events': 0}
            try:
                async for event in pipeline_events(provider, settings, prompt, 'te-IN', 'local',
                                                  'controlledbench', uuid4().hex, 1, 'auto'):
                    if event['type'] == 'audio':
                        row['cached_events'] += bool(event.get('cached'))
                        if row['first_audio_seconds'] is None:
                            row['first_audio_seconds'] = time.perf_counter()-start
                    if event['type'] == 'error':
                        row['error'] = event['code']
                    if event['type'] == 'done':
                        row.update(completed=True, reply=event['reply'], pipeline_timings_ms=event['timings_ms'],
                                   llm_metrics=event['llm_metrics'])
            except Exception as error:
                row['error'] = type(error).__name__
            rows.append(row)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(rows, ensure_ascii=False, indent=2)+'\n')
            print(json.dumps(row, ensure_ascii=False), flush=True)
    for mode in ('buffered', 'streamed'):
        times = [r['first_audio_seconds'] for r in rows if r['mode'] == mode and r['completed']]
        print(json.dumps({'mode': mode, 'completed': len(times), 'median_first_audio_seconds': statistics.median(times) if times else None}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('.local/optimization-v2/overlap-control.json'))
    asyncio.run(main(parser.parse_args()))
