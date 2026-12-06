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
2. Checks whether the pinned packages are already importable; if not, installs them offline from `wheels/pyXYZ` into `.deps/pyXYZ` using direct wheel unpacking (`zipfile.ZipFile`, avoiding `pip` startup and bytecode-compile overhead), falling back to `pip --target` or `venv` if needed.
3. Reuses `.deps/pyXYZ` on subsequent runs without reinstalling, and exports `RUN_START_EPOCH` + `PYTHONDONTWRITEBYTECODE=1` so the `80s` time guard budget (`TIME_BUDGET_SEC=80.0`) counts install time as well.

```bash
taskset -c 0 ./run.sh ../solvendo-problem-a/register_a.csv ../solvendo-problem-a/register_b.csv matches.csv
python3 ../solvendo-problem-a/check_format.py matches.csv
```

To force a specific install method for benchmarking:

```bash
RECONCILER_INSTALL_METHOD=zip taskset -c 0 ./run.sh ...
RECONCILER_INSTALL_METHOD=pip taskset -c 0 ./run.sh ...
RECONCILER_INSTALL_METHOD=venv taskset -c 0 ./run.sh ...
```
