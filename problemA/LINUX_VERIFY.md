# Linux x86_64 Verification Instructions

Docker is not available on the local macOS development machine, so live Linux execution is currently **not verified** here. Run these exact commands in **GitHub Codespaces** or **Google Colab** (Linux `x86_64`) and paste back the output:

## Option A: From GitHub repo (Codespaces / Colab)

```bash
git clone https://github.com/shribeingshri/Solvendo-Challenge.git
cd Solvendo-Challenge/problemA

python3 --version
python3 -m venv .venv
source .venv/bin/activate

PY_TAG=$(python -c "import sys; print(f'py{sys.version_info.major}{sys.version_info.minor}')")
pip install --no-index --find-links "wheels/$PY_TAG" -r requirements.txt

# Run pinned to 1 CPU core with single-thread BLAS env vars inside run.sh
taskset -c 0 ./run.sh ../solvendo-problem-a/register_a.csv ../solvendo-problem-a/register_b.csv matches.csv

# Verify output format
python3 ../solvendo-problem-a/check_format.py matches.csv
```

## Option B: From a zipped submission (`problemA.zip`)

```bash
unzip problemA.zip -d submission_test
cd submission_test/problemA

python3 --version
python3 -m venv .venv
source .venv/bin/activate

PY_TAG=$(python -c "import sys; print(f'py{sys.version_info.major}{sys.version_info.minor}')")
pip install --no-index --find-links "wheels/$PY_TAG" -r requirements.txt

taskset -c 0 ./run.sh /path/to/register_a.csv /path/to/register_b.csv matches.csv
python3 /path/to/check_format.py matches.csv
```

Please paste back the `python3 --version`, stage timings printed by `./run.sh`, and the `check_format.py` output.
