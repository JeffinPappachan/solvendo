#!/usr/bin/env python3
"""Tune match threshold against sample_key.csv; write best matches.csv."""

from __future__ import annotations

import sys
import time

from reconcile import evaluate_sample, load_register, reconcile, write_matches


def main() -> int:
    print("Loading...", flush=True)
    t0 = time.perf_counter()
    records_a = load_register("register_a.csv")
    records_b = load_register("register_b.csv")
    print(f"Loaded in {time.perf_counter() - t0:.2f}s", flush=True)

    best = None
    for thr in [0.78, 0.80, 0.82, 0.84, 0.86, 0.88]:
        t1 = time.perf_counter()
        matches = reconcile(records_a, records_b, threshold=thr)
        metrics = evaluate_sample(matches, "sample_key.csv")
        elapsed = time.perf_counter() - t1
        print(
            f"thr={thr:.2f} pairs={len(matches):5d} "
            f"P={metrics['precision']:.4f} R={metrics['recall']:.4f} "
            f"F1={metrics['f1']:.4f} tp={metrics['tp']} fp={metrics['fp']} "
            f"fn={metrics['fn']} time={elapsed:.2f}s",
            flush=True,
        )
        if best is None or metrics["f1"] > best[0]:
            best = (metrics["f1"], thr, matches, metrics)

    assert best is not None
    f1, thr, matches, metrics = best
    write_matches("matches.csv", matches)
    print(f"\nBest threshold={thr:.2f} F1={f1:.4f}", flush=True)
    print(f"Wrote {len(matches)} pairs", flush=True)
    print(metrics, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
