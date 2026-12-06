#!/usr/bin/env python3
"""Produce matches.csv + claims.json at the chosen operating point."""
import json
import time
from reconcile import evaluate_sample, load_register, reconcile, write_matches

THRESHOLD = 0.76

t0 = time.perf_counter()
ra = load_register("register_a.csv")
rb = load_register("register_b.csv")
print("loaded", round(time.perf_counter() - t0, 2), "s", flush=True)

matches = reconcile(ra, rb, threshold=THRESHOLD)
write_matches("matches.csv", matches)
metrics = evaluate_sample(matches, "sample_key.csv")
elapsed = time.perf_counter() - t0
print(metrics, flush=True)
print(f"pairs={len(matches)} time={elapsed:.2f}s", flush=True)

# Slightly discount sample metrics for claims.json: sample is not the hidden set,
# and multi-match coverage in the sample is incomplete.
claims = {
    "expected_precision": round(max(0.0, metrics["precision"] - 0.03), 2),
    "expected_recall": round(max(0.0, metrics["recall"] - 0.04), 2),
    "expected_f1": round(max(0.0, metrics["f1"] - 0.04), 2),
    "how_you_measured": (
        "Tuned on sample_key.csv (2,500 A ids; pair-set precision/recall/F1). "
        f"At threshold {THRESHOLD}, sample P={metrics['precision']:.3f}, "
        f"R={metrics['recall']:.3f}, F1={metrics['f1']:.3f} "
        f"(tp={metrics['tp']}, fp={metrics['fp']}, fn={metrics['fn']}). "
        "Reported expectations are discounted because the sample is not the "
        "hidden scoring files and does not list every valid duplicate-company pair."
    ),
}
with open("claims.json", "w", encoding="utf-8") as f:
    json.dump(claims, f, indent=2)
    f.write("\n")
print("wrote claims.json", claims, flush=True)
