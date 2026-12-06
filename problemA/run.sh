#!/usr/bin/env bash
set -euo pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1

if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo "ERROR: python3/python not found in PATH" >&2
  exit 1
fi

if [ "$#" -ne 3 ]; then
  echo "Usage: $0 <register_a.csv> <register_b.csv> <matches.csv>" >&2
  exit 2
fi

A_PATH="$("$PY" -c "import os,sys; print(os.path.abspath(sys.argv[1]))" "$1")"
B_PATH="$("$PY" -c "import os,sys; print(os.path.abspath(sys.argv[1]))" "$2")"
OUT_PATH="$("$PY" -c "import os,sys; print(os.path.abspath(sys.argv[1]))" "$3")"

cd "$(dirname "$0")"
"$PY" -m src.pipeline "$A_PATH" "$B_PATH" "$OUT_PATH"
