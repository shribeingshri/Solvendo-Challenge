#!/usr/bin/env bash
set -euo pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1

A_PATH="$(python -c "import os,sys; print(os.path.abspath(sys.argv[1]))" "$1")"
B_PATH="$(python -c "import os,sys; print(os.path.abspath(sys.argv[1]))" "$2")"
OUT_PATH="$(python -c "import os,sys; print(os.path.abspath(sys.argv[1]))" "$3")"

cd "$(dirname "$0")"
python -m src.pipeline "$A_PATH" "$B_PATH" "$OUT_PATH"
