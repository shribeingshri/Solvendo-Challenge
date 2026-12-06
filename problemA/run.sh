#!/usr/bin/env bash
set -euo pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export PYTHONDONTWRITEBYTECODE=1
export RUN_START_EPOCH="$(date +%s)"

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

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PY_TAG="$("$PY" -c "import sys; print(f'py{sys.version_info.major}{sys.version_info.minor}')")"
WHEEL_DIR="$SCRIPT_DIR/wheels/$PY_TAG"
DEPS_DIR="$SCRIPT_DIR/.deps/$PY_TAG"
METHOD_REQ="${RECONCILER_INSTALL_METHOD:-auto}"

check_deps() {
  "$1" -c "
import numpy, pandas, scipy, sklearn, rapidfuzz
assert numpy.__version__ == '1.26.2', numpy.__version__
assert pandas.__version__ == '2.1.3', pandas.__version__
assert scipy.__version__ == '1.13.1', scipy.__version__
assert sklearn.__version__ == '1.5.1', sklearn.__version__
assert rapidfuzz.__version__.startswith('3.'), rapidfuzz.__version__
" >/dev/null 2>&1
}

try_zip() {
  rm -rf "$DEPS_DIR"
  mkdir -p "$DEPS_DIR"
  "$PY" -c "
import glob, sys, zipfile
wdir, ddir = sys.argv[1], sys.argv[2]
for whl in sorted(glob.glob(wdir + '/*.whl')):
    with zipfile.ZipFile(whl) as zf:
        zf.extractall(ddir)
" "$WHEEL_DIR" "$DEPS_DIR" && check_deps "$PY"
}

try_pip() {
  rm -rf "$DEPS_DIR"
  mkdir -p "$DEPS_DIR"
  "$PY" -m pip install --no-index --find-links "$WHEEL_DIR" --target "$DEPS_DIR" -r "$SCRIPT_DIR/requirements.txt" >/dev/null 2>&1 && check_deps "$PY"
}

try_venv() {
  local vdir="$SCRIPT_DIR/.venv_$PY_TAG"
  rm -rf "$vdir"
  "$PY" -m venv "$vdir" >/dev/null 2>&1 && \
    "$vdir/bin/python" -m pip install --no-index --find-links "$WHEEL_DIR" -r "$SCRIPT_DIR/requirements.txt" >/dev/null 2>&1 && \
    check_deps "$vdir/bin/python"
}

INSTALL_METHOD="already available"
if [ "$METHOD_REQ" = "auto" ] && [ -d "$DEPS_DIR" ]; then
  export PYTHONPATH="$DEPS_DIR${PYTHONPATH:+:$PYTHONPATH}"
  if check_deps "$PY"; then
    INSTALL_METHOD="reused .deps/$PY_TAG"
  fi
fi

if [ "$METHOD_REQ" != "auto" ] || ! check_deps "$PY"; then
  if [ ! -d "$WHEEL_DIR" ]; then
    echo "ERROR: Missing offline wheel directory $WHEEL_DIR" >&2
    exit 1
  fi
  export PYTHONPATH="$DEPS_DIR${PYTHONPATH:+:$PYTHONPATH}"
  T_INST_0="$(date +%s)"

  case "$METHOD_REQ" in
    zip)
      try_zip || { echo "ERROR: zip install failed from $WHEEL_DIR" >&2; exit 1; }
      INSTALL_METHOD="zipfile unpack into .deps/$PY_TAG"
      ;;
    pip)
      try_pip || { echo "ERROR: pip --target install failed from $WHEEL_DIR" >&2; exit 1; }
      INSTALL_METHOD="pip --target .deps/$PY_TAG"
      ;;
    venv)
      try_venv || { echo "ERROR: venv install failed from $WHEEL_DIR" >&2; exit 1; }
      PY="$SCRIPT_DIR/.venv_$PY_TAG/bin/python"
      INSTALL_METHOD="venv (.venv_$PY_TAG)"
      ;;
    auto)
      if try_zip; then
        INSTALL_METHOD="zipfile unpack into .deps/$PY_TAG"
      elif try_pip; then
        INSTALL_METHOD="pip --target .deps/$PY_TAG"
      elif try_venv; then
        PY="$SCRIPT_DIR/.venv_$PY_TAG/bin/python"
        INSTALL_METHOD="venv (.venv_$PY_TAG)"
      else
        echo "ERROR: Failed to install pinned offline dependencies from $WHEEL_DIR for $PY" >&2
        exit 1
      fi
      ;;
    *)
      echo "ERROR: Unknown RECONCILER_INSTALL_METHOD='$METHOD_REQ' (expected auto|zip|pip|venv)" >&2
      exit 2
      ;;
  esac
  T_INST_1="$(date +%s)"
  INSTALL_METHOD="$INSTALL_METHOD ($((T_INST_1 - T_INST_0))s)"
fi

echo "Using Python: $PY ($("$PY" --version 2>&1)) | Dependencies: $INSTALL_METHOD"

cd "$SCRIPT_DIR"
"$PY" -m src.pipeline "$A_PATH" "$B_PATH" "$OUT_PATH"
