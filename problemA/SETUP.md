# Offline Setup Guide (Linux x86_64)

> **Platform & Python Support**
> - **Required OS / Architecture**: Linux `x86_64` (`manylinux2014_x86_64` wheels).
> - **Supported Python versions**: **3.10, 3.11, or 3.12** (vendored wheels in `wheels/py310`, `wheels/py311`, `wheels/py312`). Tested on all three versions in a GitHub Codespace (`3.10.22`, `3.11.18`, `3.12.3`).
> - **Python 3.13+ is NOT supported** because `numpy==1.26.2` has no prebuilt wheel for Python 3.13+.

This project has zero runtime network dependencies. All inference dependencies are vendored in `wheels/`:
- Python 3.10 → `wheels/py310`
- Python 3.11 → `wheels/py311`
- Python 3.12 → `wheels/py312`

## Zero-Setup Execution (Recommended)

`./run.sh` is self-contained. It automatically:
1. Selects a supported Python (`python3`/`python` if 3.10–3.12, else `python3.12`, `python3.11`, `python3.10` from `PATH`).
2. Checks whether the pinned packages are already importable; if not, installs them offline from `wheels/pyXYZ` into `.deps/pyXYZ` (using `pip --target`, falling back to `python -m zipfile -e` wheel unpacking if `pip` is missing, or `venv` as a last resort) and adds `.deps/pyXYZ` to `PYTHONPATH`.
3. Reuses `.deps/pyXYZ` on subsequent runs without reinstalling.

```bash
taskset -c 0 ./run.sh ../solvendo-problem-a/register_a.csv ../solvendo-problem-a/register_b.csv matches.csv
python3 ../solvendo-problem-a/check_format.py matches.csv
```

## Optional Manual Virtualenv Setup

```bash
PY=$(for c in python3 python3.12 python3.11 python3.10; do
  command -v "$c" >/dev/null 2>&1 || continue
  v=$("$c" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
  case "$v" in 3.10|3.11|3.12) command -v "$c"; break ;; esac
done)
"$PY" -m venv .venv
source .venv/bin/activate
PY_TAG=$(python -c "import sys; print(f'py{sys.version_info.major}{sys.version_info.minor}')")
pip install --no-index --find-links "wheels/$PY_TAG" -r requirements.txt
```
