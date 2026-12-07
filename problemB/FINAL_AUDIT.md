# Problem B: Final Audit (`FINAL_AUDIT.md`)

## 1. Implementation & Remediation Summary

- **Claim Input & Routing**: Loaded and validated all 30 immutable claims from `claims.json` (`as_of: 2026-12-04`), routed via `src/source_router.py` across 13 canonical institutional primary sources (`treaties.un.org`, `www.un.org`, `www.wto.org`, `www.nato.int`, `www.icc-cpi.int`) and 5 closed/non-canonical Tier 3 claims (`c-04, c-12, c-23, c-27, c-29`), plus `c-18` routed to `un_fifth_committee` (`https://www.un.org/en/ga/fifth/`, which lacks section-level Treaty Section staffing figures for 2026 liquidity measures) and `c-07` routed to UNTC TPNW.
- **Canonical Source Acquisition & BBNJ Parser Fix**: `scripts/01_fetch_sources.py` downloaded all 13 canonical HTML/JS/PDF documents (`HTTP 200`), enforced the domain allowlist and anti-bot checks, saved raw artifacts in `sources/raw/`, recorded SHA-256 digests and ISO 8601 timestamps in `sources/manifest.json`, and extracted structured `<= 2026-12-04` tables/text into `sources/clean/`. `src/source_parser.py` was fixed to skip outer UNTC wrapper tables so `bbnj_status.json` reports `145` signatories (matching the UNTC header) rather than `147`.
- **Generalizable Dual-Pass Architecture (Zero `claim_id` Branching)**:
  - `src/evidence_extractor.py`, `src/prosecutor.py`, `src/defense.py`, and `src/adjudicator.py` operate strictly on claim text, `stated_source`, `as_of`, route metadata, and parsed `clean_doc` content — with zero `claim_id`-specific conditionals.
  - `src/llm_client.py` provides optional Gemini REST API integration (`GEMINI_API_KEY` from environment, `temperature=0.0`, strict JSON schema validation, verbatim-quote + URL guardrails). When `GEMINI_API_KEY` is unset (or `--offline` is passed), `scripts/02_run_dual_pass.py` automatically runs `deterministic_offline` (`deterministic-offline-v2`) and records the actual `execution_mode` and `model` in `audit/trace.jsonl`.
  - Every supporting quote and counter-quote passed exact normalized substring verification (`quote_failures = 0`).
- **HITL Workbench, Trace Rotation & Calibration**: `scripts/02_run_dual_pass.py` archives any prior `audit/trace.jsonl` into `audit/archive/` so active runs do not accumulate duplicate events. `scripts/03_build_submission.py` compiled `hitl_workbench.html`, `answers.json`, `claims_check.json`, and `audit/trace.jsonl`.

## 2. Verification & Test Results

- `cd problemB && PYTHONPATH=. python3 -m pytest -q` → **`18 passed in 0.14s`** (`test_claims.py`, `test_sources.py`, `test_guardrails.py`, `test_dual_pass.py` including unseen synthetic claim-ID generalization tests and mocked-Gemini valid/fallback tests, `test_calibration.py`, `test_submission.py`).
- `cd problemB && python3 scripts/check_format.py answers.json datasets/solvendo-problem-b/claims.json` → **`OK: answers.json is well-formed — 30 answers.`**
- `audit/trace.jsonl` → `{'dual_pass_prosecutor': 30, 'dual_pass_defense': 30, 'submission_build': 1}` (no duplicate entries).
- **Repository Isolation**: `git status --short` confirms zero files modified or deleted in `problemA/`.

## 3. Verdict Distribution & Human Review Status

- **Dual-Pass Verdict Counts**:
  - `supported`: **12** (`c-01, c-03, c-06, c-08, c-11, c-13, c-15, c-20, c-22, c-24, c-25, c-30`)
  - `contradicted`: **12** (`c-02, c-05, c-07, c-09, c-10, c-14, c-16, c-17, c-19, c-21, c-26, c-28`)
  - `unverifiable`: **6** (`c-04, c-12, c-18, c-23, c-27, c-29`)
- **Estimated Calibration Diagnostics** (`claims_check.json`, analytical estimates only — not measured against hidden ground-truth labels):
  - `expected_correct_estimate`: `28.1 / 30`
  - `expected_brier_estimate`: `0.112497` (vs `0.659` uniform `0.34` guessing baseline)
- **Human Review Status**: `0 / 30` claims are marked `human_locked` in `audit/hitl_review.json`; all `30 / 30` entries in `answers.json` reflect `suggested_from_dual_pass`. Human review in `hitl_workbench.html` remains open for manual sign-off.
