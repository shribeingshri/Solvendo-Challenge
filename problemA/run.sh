#!/usr/bin/env bash
set -euo pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1

is_supported_py() {
  local cmd="$1"
  local ver
  ver="$("$cmd" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>/dev/null || true)"
  case "$ver" in
    3.10|3.11|3.12) return 0 ;;
    *) return 1 ;;
  esac
}

PY=""
DEFAULT_VER=""
for cand in python3 python; do
  if command -v "$cand" >/dev/null 2>&1; then
    if is_supported_py "$cand"; then
      PY="$(command -v "$cand")"
      break
    elif [ -z "$DEFAULT_VER" ]; then
      DEFAULT_VER="$("$cand" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>/dev/null || echo "unknown")"
    fi
  fi
done

if [ -z "$PY" ]; then
  for cand in python3.12 python3.11 python3.10; do
    if command -v "$cand" >/dev/null 2>&1 && is_supported_py "$cand"; then
      PY="$(command -v "$cand")"
      break
    fi
  done
fi

if [ -z "$PY" ]; then
  if [ -n "$DEFAULT_VER" ]; then
    echo "ERROR: Unsupported Python version $DEFAULT_VER and no python3.12, python3.11, or python3.10 found in PATH. This pipeline supports Python 3.10, 3.11, or 3.12 only (Python 3.13+ is not supported because numpy==1.26.2 has no wheel)." >&2
  else
    echo "ERROR: No supported Python (3.10, 3.11, or 3.12) found in PATH." >&2
  fi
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
