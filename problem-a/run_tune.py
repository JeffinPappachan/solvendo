#!/usr/bin/env python3
"""Quick threshold sweep after normalization fixes."""
import time
from reconcile import evaluate_sample, load_register, reconcile, write_matches

t0 = time.perf_counter()
ra = load_register("register_a.csv")
rb = load_register("register_b.csv")
print("load", round(time.perf_counter() - t0, 2), flush=True)

best = None
for thr in [0.76, 0.78, 0.80, 0.82, 0.84]:
    t1 = time.perf_counter()
    m = reconcile(ra, rb, thr)
    met = evaluate_sample(m, "sample_key.csv")
    print(
        f"thr={thr} pairs={len(m)} "
        f"P={met['precision']:.4f} R={met['recall']:.4f} F1={met['f1']:.4f} "
        f"tp={met['tp']} fp={met['fp']} fn={met['fn']} "
        f"t={time.perf_counter()-t1:.1f}s",
        flush=True,
    )
    if best is None or met["f1"] > best[0]:
        best = (met["f1"], thr, m, met)

assert best is not None
write_matches("matches.csv", best[2])
# Persist chosen threshold into a tiny sidecar for claims.json authoring.
with open("_best_threshold.txt", "w", encoding="utf-8") as f:
    f.write(f"{best[1]}\n{best[3]}\n")
print("BEST", best[1], best[3], "total", round(time.perf_counter() - t0, 2), flush=True)
