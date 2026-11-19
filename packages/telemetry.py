from contextlib import contextmanager
from time import perf_counter

from prometheus_client import Counter, Histogram

REQUESTS = Counter("bharat_requests_total", "API responses", ["method", "route", "status"])
STAGES = Histogram("bharat_stage_seconds", "Stage duration", ["stage"],
                   buckets=(.05, .1, .25, .5, 1, 2.5, 5, 10, 30, 60, 180))


@contextmanager
def timed(stage, measurements):
    start = perf_counter()
    try:
        yield
    finally:
        elapsed = perf_counter() - start
        measurements[stage] = round(elapsed * 1000, 2)
        STAGES.labels(stage).observe(elapsed)
