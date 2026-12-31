"""Measure local export analysis and rendering with synthetic data only."""
from datetime import datetime, timedelta
from statistics import median
from time import perf_counter

from yapwrapped.cards import album
from yapwrapped.stats import analyse


def benchmark(size=20_000, runs=5):
    start = datetime(2026, 1, 1, 9)
    messages = [
        {'type': 'message', 'date': (start+timedelta(seconds=37*i)).isoformat(),
         'from': f'Person {i%20}', 'from_id': f'user{i%20+1}',
         'text': ('supper tonight?', 'wait what', 'omw', 'HAHA', 'hello')[i%5]}
        for i in range(size)
    ]
    times = []
    for _ in range(runs):
        before = perf_counter()
        stats = analyse({'messages': messages})
        album(stats)
        times.append(perf_counter()-before)
        assert len(stats['awards']) == stats['people'] == 20
    print(f'{size:,} messages, {runs} runs, median {median(times):.2f}s, slowest {max(times):.2f}s')


if __name__ == '__main__':
    benchmark()
