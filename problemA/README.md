# Problem A: The Reconciler

Entity resolution pipeline matching `register_a.csv` and `register_b.csv` under a 90s single-core, offline constraint.

> Inspired by the public write-up of the Amazon ML Challenge 2026 solution (multi-channel retrieval, pair scorer, two-sided competition features, and metric-tuned decisions). All code in this repository is original.

## Architecture

1. **Normalization (`src/normalize.py`)**: Unicode NFKD accent stripping, punctuation & `&` normalization, legal suffix canonicalization/extraction, learned token & city alias maps (`artifacts/token_maps.json`), address expansion, date parsing with `DD/MM` vs `MM/DD` ambiguity, generic leading-alpha stripping on `registry_ref`, and record flags.
2. **Blocking (`src/blocking.py`)**: Deterministic forward and reverse union of Channel 1 (exact `name_core|jurisdiction`, fan-out-capped `name_core`, `registry_ref` body), Channel 2 (IDF-weighted rare-token inverted index), and Channel 3 (char 3-gram TF-IDF sparse top-8, `min_df=5`, `max_df=0.03`, `min_sim=0.20`), capped at 15 candidates per A row (`742,983` candidates; `0.9309` candidate recall).
3. **Features (`src/features.py`)**: 65 pairwise features covering string/token similarities, extra-rare-token penalties, legal form, jurisdiction, city (full equality or strict prefix match, avoiding false collisions like `"San Francisco"` vs `"San Diego"`), address, date compatibility, `registry_ref`, retrieval ranks/cosine, and record flags.
4. **Two-Stage Scoring (`src/stage1.py`, `src/stage2.py`)**: 5-fold `GroupKFold` `HistGradientBoostingClassifier` (`max_iter=80`, `learning_rate=0.12`) with `fold_models[0] >= 0.001` pre-filter before 5-model averaging, followed by full-candidate A-side and B-side competition features (`p1 >= 0.01` filter) and Stage 2 `HistGradientBoostingClassifier` (`p2`).
5. **Decision Layer & Time Guard (`src/decide.py`, `src/pipeline.py`)**: OOF F1-tuned threshold (`0.55`, `artifacts/threshold.json`) and per-A cap (`5`), deterministic tie-breaking and `(a_id, b_id)` sorting, plus an adaptive time guard (`TIME_BUDGET_SEC=80.0` from `run.sh` start, with 35%/55%/78% checkpoints).

## Verified Evaluation Summary (Leakage-Safe 3-Seed Outer 5-Fold Nested CV)

See [evaluation_report.md](evaluation_report.md) and [FINAL_AUDIT.md](FINAL_AUDIT.md) for full fold-level details and evidence labels.

- **Candidate recall (`VERIFIED`)**: `1,535 / 1,649 = 0.9309` (C1 `0.8260`, C2 `0.2038`, C3 `0.9187`).
- **3-seed leakage-safe nested CV (`VERIFIED`, seeds `42, 123, 999`, `2,498` connected components)**: Precision `0.9901`, Recall `0.9274`, F1 `0.9577` (range `0.9571–0.9586`; `4–7 / 920` zero-match A false positives).
- **Held-out blanked `registry_ref` in raw registers (`VERIFIED`, Seed 42 outer folds)**: Candidate recall `0.9236`, Precision `0.9902`, Recall `0.9187`, F1 `0.9531` (`-0.0039` vs Seed 42 clean `0.9571`).
- **Held-out corrupted registers (`VERIFIED`, Seed 42 outer folds, 15% typos + 20% dropped city/addr)**: Candidate recall `0.8678`, Precision `0.9902`, Recall `0.8587`, F1 `0.9198` (`-0.0373` vs Seed 42 clean `0.9571`).
- **Expected hidden-set performance** ([claims.json](claims.json)): Precision `0.975`, Recall `0.910`, F1 `0.941`.

## Runtime & Platform Status

- **macOS arm64 (`VERIFIED`, Python 3.12.7, single-threaded)**: `25.42s` pipeline / `27.42s` `run.sh` (Run 1) and `25.24s` pipeline / `27.71s` `run.sh` (Run 2), `935 MiB` max RSS, **byte-identical** output (`30,139` pairs, `check_format.py` OK).
- **Linux `x86_64` (final commit)**: `NOT RUN` locally (Docker unavailable on macOS); **prior commit `7d15c8f`** (`REPORTED`): `39.0s` warm / `53.4s` clean on Python `3.12.3` (GitHub Codespace, `taskset -c 0`), `44.6s` (`3.11.18`), `45.7s` (`3.10.22`).

## Setup & Usage

Requires **Linux `x86_64`** and **Python 3.10, 3.11, or 3.12** (Python 3.13+ is not supported). See [SETUP.md](SETUP.md) for offline installation from `wheels/`.

```bash
./run.sh <register_a.csv> <register_b.csv> <matches.csv>
```

## Limitations

- **Hidden-set distribution unknown**: Evaluation is based on `sample_key.csv` (2,500 A rows) and held-out synthetic corruption tests; heavier noise drops blocking recall (`0.9309` -> `0.8678` under 15% double-sided typos).
- **Platform & Python support**: Requires Linux `x86_64` and Python `3.10`, `3.11`, or `3.12` (vendored wheels in `wheels/py310`, `py311`, `py312`). Python `3.13+` is not supported because `numpy==1.26.2` has no wheel there.
- **Linux re-verification**: Final determinism edits (`~6.8s` slower blocking on Mac vs pre-refactor) have not yet been re-timed on Linux `x86_64` (`ESTIMATED` `~50s` warm / `~65s` clean on Codespace; guarded by `TIME_BUDGET_SEC=80.0`).
- **`registry_ref` not required**: Even if `registry_ref` is completely blanked in both raw inputs at inference (including blocking), held-out `F1` remains `0.9531` (`-0.0039`).
