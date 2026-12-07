# Problem B — Setup & Reproduction Guide

## 1. Environment Setup

```bash
cd problemB
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Python 3.10+ is recommended.

## 2. Optional Gemini API Configuration

By default, the pipeline runs in **deterministic offline mode** (`execution_mode = "deterministic_offline"`, `model = "deterministic-offline-v2"`) using the fetched primary source artifacts in `sources/raw/` and `sources/clean/`.

To enable live Gemini 2.5 Pro adversarial dual-pass analysis:

```bash
export GEMINI_API_KEY="your-api-key-here"
# Optional override (defaults to gemini-2.5-pro):
export GEMINI_MODEL="gemini-2.5-pro"
```

When `GEMINI_API_KEY` is set and `--offline` is not passed:
- `src/llm_client.py` sends separate stateless REST requests (`temperature=0.0`, `responseMimeType="application/json"`, strict `responseSchema`) for Prosecutor and Defense.
- Every returned `supporting_quote` or `counter_quote` is verified as an exact verbatim substring of the retrieved primary source text (`src/guardrails.py`).
- Any malformed response or hallucinated quote is rejected and logged, falling back cleanly to `deterministic_offline_fallback`.

When `GEMINI_API_KEY` is unset (or `--offline` is passed), no external LLM calls are made and the audit trace accurately records `deterministic_offline`.

## 3. Running the Full Pipeline

All commands should be run from inside `problemB/` with `PYTHONPATH=.`:

```bash
cd problemB

# 1. Fetch & parse primary sources from allowlisted official domains
PYTHONPATH=. python3 scripts/01_fetch_sources.py

# 2. Run adversarial dual-pass verification (Prosecutor + Defense)
PYTHONPATH=. python3 scripts/02_run_dual_pass.py

# Force deterministic offline mode even if GEMINI_API_KEY is set:
PYTHONPATH=. python3 scripts/02_run_dual_pass.py --offline

# 3. Build answers.json, claims_check.json, and audit/hitl_workbench.html
PYTHONPATH=. python3 scripts/03_build_submission.py
```

## 4. Verification & Format Checks

```bash
cd problemB
python3 scripts/check_format.py answers.json datasets/solvendo-problem-b/claims.json
PYTHONPATH=. python3 -m pytest -q
```

## 5. Human-in-the-Loop (HITL) Review

Open `audit/hitl_workbench.html` in a browser to inspect all 30 claims, Prosecutor/Defense evidence, and calibration diagnostics, and to manually edit/lock verdicts before exporting `audit/hitl_review.json`. By design, automated runs keep `0 / 30` claims human-locked (`review_status = "suggested_from_dual_pass"`).
