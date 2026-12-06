# Phase 1: Codebase Audit (`AUDIT.md`)

## 1. Current Architecture & Data Flow

- **Entry point**: `run.sh <register_a.csv> <register_b.csv> <matches.csv>` sets `OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1`, resolves input/output paths, and runs `python -m src.pipeline`.
- **Inference modules (`src/`)**:
  1. `src/io_utils.py`: Reads CSVs as strings (`utf-8-sig`/`utf-8`/`latin-1`), preserves empty fields and leading zeros; writes headerless `a_record_id,b_record_id`.
  2. `src/normalize.py`: Unicode NFKD, accent stripping, punctuation/`&` normalization, legal suffix canonicalization/extraction, token & city alias maps (`artifacts/token_maps.json`), address expansion, date parsing with `DD/MM`/`MM/DD` ambiguity, generic leading-alpha stripping on `registry_ref`, and record flags.
  3. `src/blocking.py`: Forward (`A->B`) and reverse (`B->A`) union of Channel 1 (exact `name_core|jurisdiction`, fan-out-capped `name_core`, `registry_ref` body), Channel 2 (IDF-weighted rare-token inverted index), and Channel 3 (char 3-gram TF-IDF sparse top-10), capped at 30 candidates per A row (~1.31M candidates).
  4. `src/features.py`: 65 `float32` pairwise features (string/token similarities, extra-rare-token IDF penalties, legal/jurisdiction/city/address/date/`registry_ref`, retrieval ranks/cosine, record flags).
  5. `src/stage1.py`: Loads `artifacts/stage1.pkl` (`5` fold `HistGradientBoostingClassifier` models + `final_model`) and averages the 5 fold models over all ~1.31M pairs.
  6. `src/stage2.py`: Computes 9 A-side & B-side competition features over the full candidate set, filters `p1 >= 0.01`, and averages 5 fold `HistGradientBoostingClassifier` models from `artifacts/stage2.pkl`.
  7. `src/decide.py`: Applies threshold `0.53` (`artifacts/threshold.json`) and `cap_per_a = 5` (strict B-ownership disabled because Phase 0 found 2 B rows mapped to >1 A row).
- **Training / offline-only scripts (`train/`)**: `eda.py`, `learn_maps.py`, `build_training.py`, `train_stage1.py`, `train_stage2.py`, `tune_threshold.py`, `evaluate.py`.
- **Development caches (`train_cache/`)**: `candidates_cache.npz` (341 MB), `stage1_preds.npz`, `stage2_preds.npz` (NOT used at inference).

## 2. Risks Identified

1. **CRITICAL — macOS-only wheels (`problemA/wheels/`)**:
   - Currently `wheels/` only contains `macosx_11_0_arm64` / `macosx_12_0_arm64` wheels for Python 3.12 (`cp312`). These will **fail** on a Linux `x86_64` grader.
   - `docker` is **not installed** on this machine, so live Linux execution cannot be verified locally and must be marked **"not verified"** with exact Linux/Colab/Codespaces verification instructions.
   - `run.sh` calls `python` without a `python3` fallback.
2. **HIGH — Runtime margin (~58.4s vs 90s limit) & missing time guard**:
   - Stage 1 + Stage 2 inference currently takes **30.58s** (52% of total 58.38s) because `predict_stage1` runs all 5 fold models on 1.31M candidates. On a slower Linux single core, 58.4s could approach or exceed 90s.
   - `pipeline.py` has **no adaptive time guard** if elapsed time approaches the budget.
3. **HIGH — `registry_ref` generalization risk**:
   - `registry_ref` numeric-body match (`ref_body`) is used in both Channel 1 blocking and `features.py` (`142/142` TP, `0` FP on sampled A). If hidden data does not share `registry_ref` suffixes (the spec says refs "differ between files"), both recall and precision could drop. We have not yet measured the **blanked `registry_ref` at inference** score.
4. **MEDIUM — Stage 1 ROC-AUC (0.99996) & CV leakage audit needed**:
   - `token_maps.json` was learned from all of `sample_key.csv` before 5-fold CV, which introduces minor map-learning leakage into CV metrics.
   - Feature-group ablation is needed to confirm Stage 1's `0.99996` ROC-AUC is genuine and not driven by leakage or a single fragile feature.
5. **MEDIUM — Clean-room packaging & `.gitignore`**:
   - `.gitignore` excludes `train_cache/` and `__pycache__/`, which is good, and does NOT exclude `artifacts/` or `wheels/` — we must verify a clean-room directory with only submission files runs with zero dependency on `train_cache/`, `sample_key.csv`, or macOS paths.
6. **LOW — Candidate recall ceiling (0.9388)**:
   - 101 positive pairs are missed by blocking (88 with blank or completely different names). Worth checking only if time remains after Phases 1–6 and 8.

## 3. Proposed Changes (Pending Approval to Proceed)

- **Phase 2**: Pin common `numpy`, `scipy`, `scikit-learn`, `pandas`, `rapidfuzz` versions with `manylinux2014_x86_64` wheels for Python 3.10, 3.11, and 3.12 (`wheels/py310`, `wheels/py311`, `wheels/py312`), update `SETUP.md` and `run.sh` (`python3` fallback), and retrain/re-save `stage1.pkl`/`stage2.pkl` if the pinned `scikit-learn` version changes.
- **Phase 3**: Profile Stage 1+2 and blocking; test using `final_model` (or fewer trees / fast pre-filter) to cut total runtime from ~58s to <=45s without losing >0.003 F1, and add an adaptive time guard in `pipeline.py`.
- **Phase 4**: Build and test a clean-room submission directory in a fresh venv with `--no-index`.
- **Phases 5–6**: Audit `registry_ref` (including blanked-ref inference), run feature-group ablation on Stage 1, and quantify `token_maps.json` CV leakage.
- **Phase 8–10**: Update `claims.json` (`how_you_measured`), `README.md`, `EXPERIMENTS.md`, and run final acceptance checklist.


## 4. Post-Audit Resolution Status

- **Linux x86_64 wheels & verification**: **RESOLVED & VERIFIED**. Vendored `manylinux2014_x86_64` wheels for Python `3.10`, `3.11`, and `3.12` (`numpy==1.26.2`, `pandas==2.1.3`, `scipy==1.13.1`, `scikit-learn==1.5.1`, `rapidfuzz==3.13.0`). Verified offline in a GitHub Codespace on 1 pinned core: `39.0s` (`3.12.3`), `44.6s` (`3.11.18`), `45.7s` (`3.10.22`), all `30,306` pairs, `check_format.py` OK, byte-identical sorted outputs. Python 3.13+ is explicitly unsupported and guarded in `run.sh`.
- **Runtime & time guard**: **RESOLVED**. Optimized Stage 1 (`max_iter=80`, `fold_models[0] >= 0.001` pre-filter) and blocking (`cap_per_a=15, c3_topk=8, min_df=5, max_df=0.03, min_sim=0.20`), cutting Mac runtime to ~`19s` and Linux 1-core runtime to `39.0–45.7s` (well under `90s`), with an adaptive time guard at `TIME_BUDGET_SEC=55.0`.
- **`registry_ref` generalization**: **AUDITED**. Blanking `registry_ref` in raw inputs (including blocking) gives candidate recall `0.9236` and `F1=0.9585` (`P=0.9961, R=0.9236`).
- **Map-learning leakage & Stage 1 ROC-AUC**: **AUDITED**. Learning token/city maps strictly inside training folds gives `F1=0.9578` vs `0.9583` 3-seed mean (`-0.0005` difference); feature-group ablations confirm no target/key leakage.
- **Clean-room submission**: **VERIFIED** in isolated `/tmp` directory with zero dependency on `train_cache/`, `sample_key.csv`, or `train/`.
