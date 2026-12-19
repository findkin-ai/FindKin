"""Bounded, identity-free local measurements for the two single-process services."""
import json
import os
import threading
import time
from app.core import root

lock = threading.Lock()


def record(name, start, failed=False):
    path = root / (name + ".jsonl")
    with lock:
        try:
            if path.exists() and path.stat().st_size > 128000:
                path.replace(path.with_suffix(".previous"))
            with path.open("a") as out:
                out.write(json.dumps([round(1000 * (time.perf_counter() - start), 2), bool(failed)]) + "\n")
        except OSError:
            pass


def summary(name):
    path = root / (name + ".jsonl")
    data = []
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                data.append(json.loads(line))
            except ValueError:
                continue
    times = sorted(t for t, _ in data)
    return dict(samples=len(data), p95_ms=times[int(0.95 * (len(times)-1))] if times else None,
                failures=sum(failed for _, failed in data))
