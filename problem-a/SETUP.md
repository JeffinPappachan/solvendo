# Problem A — Setup

## Requirements

- Python 3.10 or newer
- Standard library only (no `pip install`)

## Run

```bash
chmod +x run.sh
./run.sh register_a.csv register_b.csv matches.csv
```

Equivalent:

```bash
python3 reconcile.py register_a.csv register_b.csv matches.csv
```

Expected runtime: well under 90 seconds on one CPU core for ~50k × 50k rows.

## Format check

```bash
python3 check_format.py matches.csv
```

## Optional local scoring

If `sample_key.csv` is present:

```bash
python3 tune_threshold.py
```

This sweeps thresholds and reports precision / recall / F1 on the sample only.
