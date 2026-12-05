# Problem A: The Reconciler

Entity resolution pipeline matching `register_a.csv` and `register_b.csv` under a 90s single-core, offline constraint.

> Inspired by the public write-up of the Amazon ML Challenge 2026 solution (multi-channel retrieval, pair scorer, two-sided competition features, and metric-tuned decisions). All code in this repository is original.

## Architecture

1. **Normalization (`src/normalize.py`)**: Unicode NFKD accent stripping, punctuation & `&` normalization, legal suffix canonicalization/extraction, learned token & city alias maps (`artifacts/token_maps.json`), address expansion, date parsing with DD/MM vs MM/DD ambiguity handling, and record flags.
2. **Blocking (`src/blocking.py`)**: Forward and reverse union of Channel 1 (exact `name_core|jurisdiction`, fan-out-capped `name_core`, `registry_ref` body), Channel 2 (IDF-weighted rare-token inverted index), and Channel 3 (char 3-gram TF-IDF sparse top-k), capped at 30 candidates per A row.
3. **Features (`src/features.py`)**: 65 pairwise features covering string/token similarities, extra-rare-token penalties, legal form, jurisdiction, city, address, date compatibility, `registry_ref`, retrieval ranks/cosine, and record flags.
4. **Two-Stage Scoring (`src/stage1.py`, `src/stage2.py`)**: 5-fold `GroupKFold` `HistGradientBoostingClassifier` for Stage 1 (`p1`), followed by full-candidate-set A-side and B-side competition features (`p1 >= 0.01` filter for Stage 2 scoring) and Stage 2 `HistGradientBoostingClassifier` (`p2`).
5. **Decision Layer (`src/decide.py`)**: Nested-CV F1-tuned threshold (`0.53`) and per-A cap (`5`). Strict B-ownership pruning is disabled because Phase 0 EDA found 2 B rows mapped to multiple A rows in `sample_key.csv`.

## Measured Performance & Runtime

- **Single-core runtime** (`./run.sh ../solvendo-problem-a/register_a.csv ../solvendo-problem-a/register_b.csv matches.csv`):
  - Load + Normalize: `1.30s` (50,000 A, 50,000 B)
  - Blocking: `15.18s` (1,307,964 candidates)
  - Features: `10.97s` (65 features)
  - Stage 1 + 2: `30.58s`
  - Decide + Write: `0.05s` (30,534 matches written)
  - **Total: `58.38s`** (under the 60s target and 90s limit)
- **Format check**: `check_format.py matches.csv` -> `OK: matches.csv is well-formed — 30,534 unique pairs.`
- **Nested 5-fold CV**: Precision `0.9853`, Recall `0.9357`, F1 `0.9598` (see `evaluation_report.md` and `claims.json`).

## Setup & Usage

See [SETUP.md](SETUP.md) for offline installation from `wheels/`.

```bash
./run.sh <register_a.csv> <register_b.csv> <matches.csv>
```
