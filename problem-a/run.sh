#!/usr/bin/env bash
# Run the reconciler offline on a clean Linux host.
# Usage: ./run.sh register_a.csv register_b.csv matches.csv
set -euo pipefail

if [[ $# -ne 3 ]]; then
  echo "Usage: ./run.sh register_a.csv register_b.csv matches.csv" >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "${SCRIPT_DIR}/reconcile.py" "$1" "$2" "$3"
