# Problem A: The Reconciler

Entity resolution pipeline matching `register_a.csv` and `register_b.csv` under a 90s single-core, offline constraint.

> Inspired by the public write-up of the Amazon ML Challenge 2026 solution (multi-channel retrieval, pair scorer, two-sided competition features, and metric-tuned decisions). All code in this repository is original.

## Architecture

1. **Normalization (`src/normalize.py`)**: Unicode NFKD accent stripping, punctuation & `&` normalization, legal suffix canonicalization/extraction, learned token & city alias maps (`artifacts/token_maps.json`), address expansion, date parsing with `DD/MM` vs `MM/DD` ambiguity, generic leading-alpha stripping on `registry_ref`, and record flags.
2. **Blocking (`src/blocking.py`)**: Forward and reverse union of Channel 1 (exact `name_core|jurisdiction`, fan-out-capped `name_core`, `registry_ref` body), Channel 2 (IDF-weighted rare-token inverted index), and Channel 3 (char 3-gram TF-IDF sparse top-8, `min_df=5`, `max_df=0.03`, `min_sim=0.20`), capped at 15 candidates per A row (`742,990` candidates; `0.9309` candidate recall).
3. **Features (`src/features.py`)**: 65 pairwise features covering string/token similarities, extra-rare-token penalties, legal form, jurisdiction, city, address, date compatibility, `registry_ref`, retrieval ranks/cosine, and record flags.
4. **Two-Stage Scoring (`src/stage1.py`, `src/stage2.py`)**: 5-fold `GroupKFold` `HistGradientBoostingClassifier` (`max_iter=80`, `learning_rate=0.12`) with `fold_models[0] >= 0.001` pre-filter before 5-model averaging, followed by full-candidate A-side and B-side competition features (`p1 >= 0.01` filter) and Stage 2 `HistGradientBoostingClassifier` (`p2`).
5. **Decision Layer & Time Guard (`src/decide.py`, `src/pipeline.py`)**: Nested-CV F1-tuned threshold (`0.20`) and per-A cap (`5`), plus an adaptive time guard (`TIME_BUDGET_SEC=80.0` from `run.sh` start, with 35%/55%/78% checkpoints).

## Linux x86_64 Verification (GitHub Codespace, 1 Pinned Core, Offline `wheels/`)

| Python Version | Wall Time (real) | `check_format.py` | Matches | Cross-Version Parity |
|---|---:|---|---:|---|
| Python 3.12.3 (warm `.deps`) | `39.0 s` | OK | 30,306 | Byte-identical sorted output |
| Python 3.12.3 (clean, `zip` unpack `7s`) | `~55 s` | OK | 30,306 | Byte-identical sorted output |
| Python 3.11.18 (warm) | `44.6 s` | OK | 30,306 | Byte-identical sorted output |
| Python 3.10.22 (warm) | `45.7 s` | OK | 30,306 | Byte-identical sorted output |

- **Apple Silicon (1 thread)**: `19.16s` total.

## Validation Summary

- **Candidate recall**: `1,535 / 1,649 = 0.9309` (`0.9236` when `registry_ref` is blanked in raw inputs).
- **Nested 5-fold CV (3-seed mean)**: Precision `0.9909`, Recall `0.9278`, F1 `0.9583` (range `0.9577–0.9586`).
- **In-fold map learning nested CV (Seed 42)**: Precision `0.9896`, Recall `0.9279`, F1 `0.9578` (`-0.0005` vs 3-seed mean, `+0.0001` vs Seed 42 global maps).
- **Blanked `registry_ref` at raw input**: Precision `0.9961`, Recall `0.9236`, F1 `0.9585` (`TP=1,523, FP=6`).
- **Expected hidden-set performance** ([claims.json](claims.json)): Precision `0.975`, Recall `0.912`, F1 `0.942`.

## Setup & Usage

Requires **Linux `x86_64`** and **Python 3.10, 3.11, or 3.12** (Python 3.13+ is not supported). See [SETUP.md](SETUP.md) for offline installation from `wheels/`.

```bash
./run.sh <register_a.csv> <register_b.csv> <matches.csv>
```

## Limitations

- **Hidden-set distribution unknown**: Evaluation is based on `sample_key.csv` (2,500 A rows) and synthetic corruption tests; hidden-set noise or schema drift could reduce F1.
- **Platform & Python support**: Requires Linux `x86_64` and Python `3.10`, `3.11`, or `3.12` (vendored wheels in `wheels/py310`, `py311`, `py312`). Python `3.13+` is not supported because `numpy==1.26.2` has no wheel there.
- **Time guard behaviour & cost**: `TIME_BUDGET_SEC=80.0` (from `run.sh` start) does not fire on a clean Codespace run (`53.4 s` real, including `6 s` offline wheel unpack). On much slower hardware, tightening to `cap=10` and a single Stage 1 model keeps runtime under `90 s` at a cost of at most `0.006` F1.
- **`registry_ref` not required**: Even if `registry_ref` is completely blanked in both raw inputs at inference (including blocking), the pipeline still achieves `F1 = 0.9585` (`P = 0.9961, R = 0.9236`).
