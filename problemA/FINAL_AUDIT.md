# Problem A: Final Audit (`FINAL_AUDIT.md`)

## 1. Baseline State (at start of audit)

- **Repository / Branch / Commit**: `main` at `0e660c785a3ac3f5aeab2e1130befbce454c8d2c` (`VERIFIED`).
- **Environment**: `macOS 27.2 (Build 26B123)`, `arm64`, `Python 3.12.7` (`VERIFIED`).
- **Official PDF**: Not present on disk in `/Users/shriii/Solvendo_ml` (`UNAVAILABLE` locally; official specification in prompt and `solvendo-problem-a/check_format.py` used as source of truth).
- **Datasets present**: `solvendo-problem-a/register_a.csv`, `register_b.csv`, `sample_key.csv`, `check_format.py` (`VERIFIED`).
- **Baseline checks (`VERIFIED`)**: `pytest -q tests/` (`14 passed in 3.16s`), `check_format.py matches.csv` (`30,305` pairs).

## 2. Issues Identified & Fixes Implemented

1. **Cross-stage evaluation leakage (`FIXED`)**:
   - *Issue*: `train_stage2.py` trained Stage 2 folds on `oof_p1` using the same 5 folds as Stage 1 (allowing outer-val labels to indirectly influence Stage 2 training), `evaluate.py` ran robustness/blanking in-sample on final artifacts, and earlier 3-seed CV re-split single-split `oof_p2` predictions.
   - *Fix*: Implemented strictly leakage-safe 3-seed outer 5-fold CV (`train/nested_eval.py`) using `2,498` connected components over `(a_record_id, b_record_id)`, fold-local token/city maps, inner 5-fold Stage 1 cross-fitting within `outer_train`, Stage 2 + threshold tuning strictly within `outer_train`, and strictly held-out robustness evaluation on Seed 42 outer validation folds.
2. **Non-deterministic tie-breaking & output order (`FIXED`)**:
   - *Issue*: `set()` tie order in `_channel2_rare_tokens`, `np.argpartition` / unsorted ties in `_sparse_topk` and `generate_candidates`, and `np.argsort(-sel_p)` without secondary keys or output sorting in `decide.py`.
   - *Fix*: Deterministic `(-idf, token)` and `(-score, idx)` / `np.lexsort` tie-breaking across `src/blocking.py` and `src/decide.py`, plus canonical `out.sort()` before writing `matches.csv`.
3. **City 4-char prefix false positives (`FIXED`)**:
   - *Issue*: `src/features.py` treated distinct cities sharing a 4-char prefix (e.g., `"San Francisco"` vs `"San Diego"`) as `city_agree=1`.
   - *Fix*: Replaced with `ca_n.startswith(cb_n) or cb_n.startswith(ca_n)` (when both lengths >= 3).
4. **Regression tests (`ADDED`)**:
   - Added `tests/test_leakage_and_determinism.py` (7 tests covering cross-stage leakage guard, fold-local map isolation, connected-component grouping, deterministic blocking ties, city-prefix non-collision, multi-match/zero-match decisions, and time guard fallback). Total suite: **21 tests passing**.
5. **Documentation & claims reconciliation (`FIXED`)**:
   - Reconciled `claims.json`, `README.md`, `EXPERIMENTS.md`, `evaluation_report.md`, and `FINAL_AUDIT.md` with clear `VERIFIED` / `REPORTED` / `ESTIMATED` / `NOT RUN` labels.

## 3. Final Verified Metrics & Evidence Labels

| Metric / Check | Result | Evidence Label |
|---|---|---|
| Test suite (`pytest -v tests/`) | `21 passed in 1.78s` | `VERIFIED` |
| Candidate recall (`cap=15, c3_topk=8, min_df=5, max_df=0.03, min_sim=0.20`) | `1,535 / 1,649 = 0.9309` (`742,983` cands) | `VERIFIED` |
| 3-seed leakage-safe nested CV (Seeds `42, 123, 999`) | `P=0.9901, R=0.9274, F1=0.9577` (`[0.9571, 0.9586]`) | `VERIFIED` |
| Held-out blanked `registry_ref` (Seed 42 outer folds) | `CandRecall=0.9236, P=0.9902, R=0.9187, F1=0.9531` | `VERIFIED` |
| Held-out corrupted inputs (15% typos, 20% dropped city/addr) | `CandRecall=0.8678, P=0.9902, R=0.8587, F1=0.9198` | `VERIFIED` |
| Deterministic `run.sh` (macOS arm64, Python 3.12.7, 1 thread) | `25.42s`/`25.24s` pipeline (`27.42s`/`27.71s` `run.sh`), `935 MiB` RSS, byte-identical | `VERIFIED` |
| Output format (`check_format.py problemA/matches.csv`) | `OK: 30,139 unique pairs` | `VERIFIED` |
| Linux `x86_64` execution on final commit | Not run locally (no Docker); prior `7d15c8f` Codespace: `39.0s` warm / `53.4s` clean (`3.12.3`) | `NOT RUN` (final commit) / `REPORTED` (`7d15c8f`) |
| Projected Linux `x86_64` runtime for final commit | `~50s` warm / `~65s` clean (under `90s`, `TIME_BUDGET_SEC=80.0`) | `ESTIMATED` |

## 4. Exact Commands for Reproduction

```bash
# Unit + leakage regression tests
cd problemA && PYTHONPATH=. pytest -v tests/

# Strictly leakage-safe 3-seed nested CV + held-out robustness
cd problemA && OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONPATH=. python3 train/nested_eval.py

# End-to-end deterministic inference + format check (from repo root)
./problemA/run.sh solvendo-problem-a/register_a.csv solvendo-problem-a/register_b.csv problemA/matches.csv
python3 solvendo-problem-a/check_format.py problemA/matches.csv
```
