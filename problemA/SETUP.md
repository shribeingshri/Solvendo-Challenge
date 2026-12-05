# Offline Setup Guide

This project has zero runtime network dependencies. All Python dependencies are vendored in `wheels/`.

## 1. Create a clean virtual environment (Python 3.10+)

```bash
python3 -m venv .venv
source .venv/bin/activate
```

## 2. Install dependencies offline from `wheels/`

```bash
pip install --no-index --find-links wheels -r requirements.txt
```

## 3. Run inference

```bash
./run.sh <register_a.csv> <register_b.csv> <matches.csv>
```

For example (from the `problemA/` directory):

```bash
./run.sh ../solvendo-problem-a/register_a.csv ../solvendo-problem-a/register_b.csv matches.csv
python3 ../solvendo-problem-a/check_format.py matches.csv
```

## Choice of `rapidfuzz`

`rapidfuzz` is included in `requirements.txt` and vendored in `wheels/` for fast C++ string similarity computation within the 60s single-core runtime budget.
