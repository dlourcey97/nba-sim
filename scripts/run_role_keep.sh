#!/bin/bash
set -euo pipefail
export DATA_DIR=/Users/deanlourcey/nba_data
export OMP_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
ROOT=/Users/deanlourcey/Documents/nba-sim
PY="$ROOT/.venv/bin/python"
cd "$ROOT"
echo "BASELINE 2025-26"
PYTHONPATH="$ROOT" "$PY" -u scripts/role_keep.py baseline 2025-26
echo "VARIANT 2025-26"
PYTHONPATH="$ROOT" "$PY" -u scripts/role_keep.py variant 2025-26
echo "BOOTSTRAP 2025-26"
PYTHONPATH="$ROOT" "$PY" -u scripts/role_keep.py bootstrap 2025-26
echo "BASELINE 2024-25"
PYTHONPATH="$ROOT" "$PY" -u scripts/role_keep.py baseline 2024-25
echo "VARIANT 2024-25"
PYTHONPATH="$ROOT" "$PY" -u scripts/role_keep.py variant 2024-25
echo "BOOTSTRAP 2024-25"
PYTHONPATH="$ROOT" "$PY" -u scripts/role_keep.py bootstrap 2024-25
echo "ROLE KEEP CHAIN DONE"
