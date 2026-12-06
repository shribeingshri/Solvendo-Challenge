# Offline Setup Guide (Linux x86_64)

This project has zero runtime network dependencies. Linux `manylinux2014_x86_64` wheels are vendored per Python minor version:

- Python 3.10 -> `wheels/py310`
- Python 3.11 -> `wheels/py311`
- Python 3.12 -> `wheels/py312`

**Assumptions (undocumented grader environment):**
- Grader OS/Arch: Linux `x86_64` (`manylinux2014_x86_64` compatible).
- Grader Python: 3.10, 3.11, or 3.12 (with `scikit-learn==1.5.1` matching the serialized `artifacts/*.pkl` models).

## 1. Create a clean virtual environment & detect wheel folder

```bash
python3 -m venv .venv
source .venv/bin/activate
PY_TAG=$(python -c "import sys; print(f'py{sys.version_info.major}{sys.version_info.minor}')")
echo "Using wheel folder: wheels/$PY_TAG"
```

## 2. Install dependencies offline

```bash
pip install --no-index --find-links "wheels/$PY_TAG" -r requirements.txt
```

## 3. Run inference (single CPU core)

```bash
taskset -c 0 ./run.sh ../solvendo-problem-a/register_a.csv ../solvendo-problem-a/register_b.csv matches.csv
python3 ../solvendo-problem-a/check_format.py matches.csv
```
