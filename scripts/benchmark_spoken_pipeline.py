"""Compare full-reply and clause-streaming paths locally; no synthetic model timings."""
import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path
from uuid import uuid4

import httpx

from apps.api.settings import Settings

PROMPTS = ['నమస్కారం, నాకు సహాయం చేస్తారా?', 'నా order గురించి సమాచారం కావాలి.',
           'Please explain how you can help me.']


async def main(args):
    settings = Settings()
    key = next(k for k, principal in settings.api_keys.items() if principal['role'] == 'admin')
    rows = []
    async with httpx.AsyncClient(base_url=args.url, headers={'Authorization': 'Bearer '+key}, timeout=180) as client:
        for mode in ('full_reply', 'clauses'):
            for i, prompt in enumerate([PROMPTS[0]] + PROMPTS * args.rounds):
                call = uuid4().hex
                start = time.perf_counter()
                row = {'mode': mode, 'prompt': prompt, 'warmup': i == 0, 'completed': False,
                       'first_audio_seconds': None, 'first_clause_seconds': None, 'cached_audio_events': 0,
                       'audio_events': 0, 'reply': ''}
                try:
                    if mode == 'full_reply':
                        response = await client.post('/v1/llm/respond', json={
                            'text': prompt, 'language_code': 'te-IN', 'mood': 'auto', 'spoken_reply': True})
                        response.raise_for_status()
                        data = response.json()
                        row['reply'] = data['reply']
                        row['llm_full_seconds'] = time.perf_counter() - start
                        path = '/v1/tts/realtime/stream'
                        payload = {'call_id': call, 'turn_id': 1, 'text': data['reply'],
                                   'delivery': data['input_sentiment']['selected_mood']}
                    else:
                        path = '/v1/assistant/stream'
                        payload = {'call_id': call, 'turn_id': 1, 'text': prompt,
                                   'language_code': 'te-IN', 'mood': 'auto'}
                    async with client.stream('POST', path, json=payload) as response:
                        response.raise_for_status()
                        async for raw in response.aiter_lines():
                            event = json.loads(raw)
                            if event['type'] == 'text' and row['first_clause_seconds'] is None:
                                row['first_clause_seconds'] = time.perf_counter() - start
                            if event['type'] == 'audio':
                                row['audio_events'] += 1
                                row['cached_audio_events'] += bool(event.get('cached'))
                                if row['first_audio_seconds'] is None:
                                    row['first_audio_seconds'] = time.perf_counter() - start
                            if event['type'] == 'error':
                                row['error'] = event['code']
                            if event['type'] == 'done':
                                row['completed'] = True
                                row['reply'] = event.get('reply', row['reply'])
                                row['pipeline_timings_ms'] = event.get('timings_ms')
                                row['llm_metrics'] = event.get('llm_metrics')
                except (httpx.HTTPError, KeyError, ValueError) as error:
                    row['error'] = type(error).__name__
                row['wall_seconds'] = time.perf_counter()-start
                rows.append(row)
                print(json.dumps(row, ensure_ascii=False), flush=True)
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(rows, ensure_ascii=False, indent=2)+'\n')
    for mode in ('full_reply', 'clauses'):
        values = [r['first_audio_seconds'] for r in rows if r['mode'] == mode and not r['warmup'] and r['completed'] and r['first_audio_seconds'] is not None]
        print(json.dumps({'mode': mode, 'completed_warm': len(values), 'median_first_audio': statistics.median(values) if values else None}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:8000')
    parser.add_argument('--rounds', type=int, default=2)
    parser.add_argument('--output', type=Path, default=Path('.local/optimization-v2/spoken-results.json'))
    asyncio.run(main(parser.parse_args()))
