# Offline Setup Guide (Linux x86_64)

> **Platform & Python Support**
> - **Required OS / Architecture**: Linux `x86_64` (`manylinux2014_x86_64` wheels).
> - **Supported Python versions**: **3.10, 3.11, or 3.12** (vendored wheels in `wheels/py310`, `wheels/py311`, `wheels/py312`). Tested on all three versions in a GitHub Codespace (`3.10.22`, `3.11.18`, `3.12.3`).
> - **Python 3.13+ is NOT supported** because `numpy==1.26.2` has no prebuilt wheel for Python 3.13+.

This project has zero runtime network dependencies. All inference dependencies are vendored in `wheels/`:
- Python 3.10 → `wheels/py310`
- Python 3.11 → `wheels/py311`
- Python 3.12 → `wheels/py312`

## 1. Select a supported Python & create a clean virtual environment

If your default `python3` is 3.13+, pick `python3.12`, `python3.11`, or `python3.10`:

```bash
PY=$(for c in python3 python3.12 python3.11 python3.10; do
  command -v "$c" >/dev/null 2>&1 || continue
  v=$("$c" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
  case "$v" in 3.10|3.11|3.12) command -v "$c"; break ;; esac
done)
test -n "$PY" || { echo "ERROR: Python 3.10, 3.11, or 3.12 required"; exit 1; }

"$PY" -m venv .venv
source .venv/bin/activate
PY_TAG=$(python -c "import sys; print(f'py{sys.version_info.major}{sys.version_info.minor}')")
echo "Using $(python --version) and wheel folder: wheels/$PY_TAG"
```

## 2. Install dependencies offline

```bash
pip install --no-index --find-links "wheels/$PY_TAG" -r requirements.txt
```

## 3. Run inference (single CPU core)

`./run.sh` automatically checks `python3`/`python` and falls back to `python3.12`, `python3.11`, or `python3.10` in `PATH` if the default `python3` is unsupported:

```bash
taskset -c 0 ./run.sh ../solvendo-problem-a/register_a.csv ../solvendo-problem-a/register_b.csv matches.csv
python3 ../solvendo-problem-a/check_format.py matches.csv
```
