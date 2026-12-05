# Problem A: The Reconciler — Architecture Specification

1. **Input**: `register_a.csv`, `register_b.csv` (~50k rows each). Output: headerless `matches.csv` (`a_record_id,b_record_id`).
2. **Constraints**: Single process, single core (`OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`), offline at runtime, < 90s wall time, no training at runtime.
3. **Stages**:
   - `src/io_utils.py`: CSV reader (preserves empty fields and leading zeros) and headerless match writer.
   - `src/normalize.py`: Unicode NFKD accent stripping, `&` and punctuation normalization, canonical legal suffix extraction, learned token & city alias maps (`artifacts/token_maps.json`), address abbreviation expansion, date parsing with `DD/MM` vs `MM/DD` ambiguity, `registry_ref` cleaning, and record flags.
   - `src/blocking.py`: Forward (A->B) and reverse (B->A) union of Channel 1 (exact keys), Channel 2 (IDF-weighted rare-token inverted index), and Channel 3 (char 3-gram TF-IDF sparse top-k), capped at 30 candidates per A row.
   - `src/features.py`: 65 pairwise similarity, token-IDF coverage, extra-rare-token penalty, field agreement/conflict/missing, retrieval, and flag features.
   - `src/stage1.py`: 5-fold `GroupKFold` `HistGradientBoostingClassifier` averaged ensemble (`artifacts/stage1.pkl`).
   - `src/stage2.py`: Full-candidate A-side and B-side competition features + 5-fold `HistGradientBoostingClassifier` ensemble (`artifacts/stage2.pkl`) on pairs with `p1 >= 0.01`.
   - `src/decide.py`: F1-tuned threshold (`0.53`) and per-A cap (`5`) from `artifacts/threshold.json`.
   - `src/pipeline.py` & `run.sh`: End-to-end single-core inference orchestration with per-stage timing logs.
