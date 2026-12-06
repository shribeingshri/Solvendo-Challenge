# Problem A: The Reconciler

Entity resolution pipeline matching `register_a.csv` and `register_b.csv` under a 90s single-core, offline constraint.

> Inspired by the public write-up of the Amazon ML Challenge 2026 solution (multi-channel retrieval, pair scorer, two-sided competition features, and metric-tuned decisions). All code in this repository is original.

## Architecture

1. **Normalization (`src/normalize.py`)**: Unicode NFKD accent stripping, punctuation & `&` normalization, legal suffix canonicalization/extraction, learned token & city alias maps (`artifacts/token_maps.json`), address expansion, date parsing with `DD/MM` vs `MM/DD` ambiguity, generic leading-alpha stripping on `registry_ref`, and record flags.
2. **Blocking (`src/blocking.py`)**: Forward and reverse union of Channel 1 (exact `name_core|jurisdiction`, fan-out-capped `name_core`, `registry_ref` body), Channel 2 (IDF-weighted rare-token inverted index), and Channel 3 (char 3-gram TF-IDF sparse top-8, `min_df=5`, `max_df=0.03`, `min_sim=0.20`), capped at 15 candidates per A row (`742,990` candidates; `0.9309` candidate recall).
3. **Features (`src/features.py`)**: 65 pairwise features covering string/token similarities, extra-rare-token penalties, legal form, jurisdiction, city, address, date compatibility, `registry_ref`, retrieval ranks/cosine, and record flags.
4. **Two-Stage Scoring (`src/stage1.py`, `src/stage2.py`)**: 5-fold `GroupKFold` `HistGradientBoostingClassifier` (`max_iter=80`, `learning_rate=0.12`) with `fold_models[0] >= 0.001` pre-filter before 5-model averaging, followed by full-candidate A-side and B-side competition features (`p1 >= 0.01` filter) and Stage 2 `HistGradientBoostingClassifier` (`p2`).
5. **Decision Layer & Time Guard (`src/decide.py`, `src/pipeline.py`)**: Nested-CV F1-tuned threshold (`0.20`) and per-A cap (`5`), plus an adaptive time guard (`TIME_BUDGET_SEC=55.0`).

## Measured Performance & Runtime

- **Linux x86_64 (GitHub Codespace, Python 3.12.3, 1 CPU core via `taskset -c 0`)**: **`39.0s` real**, `check_format.py` OK (`30,306` pairs).
- **Apple Silicon (1 thread)**: **`18.69s`** total (`Load+Norm 1.13s`, `Blocking 8.81s`, `Features 6.02s`, `Stage 1+2 2.47s`, `Decide+Write 0.02s`).
- **Nested 5-fold CV (3-seed mean)**: Precision `0.9909`, Recall `0.9278`, F1 `0.9583` (range `0.9577–0.9586`).
- **Blanked `registry_ref` at raw input**: Precision `0.9961`, Recall `0.9236`, F1 `0.9585`.
- **Expected hidden-set performance** ([claims.json](claims.json)): Precision `0.975`, Recall `0.912`, F1 `0.942`.

## Setup & Usage

See [SETUP.md](SETUP.md) for offline installation from `wheels/py310`, `wheels/py311`, or `wheels/py312`.

```bash
./run.sh <register_a.csv> <register_b.csv> <matches.csv>
```
