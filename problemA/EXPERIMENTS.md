# Experiment Log (`EXPERIMENTS.md`)

## 1. Runtime Optimization & Time Guard (Phase 3)

| Experiment | Runtime (1-core M-series) | Matches | Sampled P | Sampled R | Sampled F1 | Decision |
|---|---:|---:|---:|---:|---:|---|
| Baseline (5 Stage 1 models on all 1.31M pairs) | 58.38s (Stage 1+2: 30.58s) | 30,534 | 0.9987 | 0.9388 | 0.9678 | Replaced |
| **Stage 1 pre-filter (`fold_models[0] >= 0.0005`)** | **33.72s (Stage 1+2: 7.62s)** | **30,542** | **0.9981** | **0.9388** | **0.9675** | **Adopted** (-24.66s, -0.0003 F1) |
| Time guard forced (`TIME_BUDGET_SEC=20`) | 27.27s | 30,402 | 0.9981 | 0.9363 | 0.9662 | Verified fallback (-0.0013 F1) |

*Note on Apple Silicon vs cloud x86*: `33.72s` on Apple Silicon gives a ~2.6x margin under the `90s` limit (allowing up to ~2.5x single-core x86 slowdown before approaching 90s; adaptive time guard triggers at 35%/55%/78% of budget).

## 2. `registry_ref` Audit (Phase 5)

| Variant | Precision | Recall | F1 | FP |
|---|---:|---:|---:|---:|
| Current (with `registry_ref` features, OOF) | 0.9891 | 0.9345 | 0.9610 | 17 |
| Retrained WITHOUT `registry_ref` features (OOF) | 0.9910 | 0.9327 | 0.9609 | 14 |
| **Blanked `registry_ref` in both files at inference** | **0.9980** | **0.9309** | **0.9633** | **3** |

## 3. Stage 1 Feature-Group Ablation (Phase 6)

| Group Removed | ROC-AUC | PR-AUC | F1 (overall) | P | R |
|---|---:|---:|---:|---:|---:|
| None (Full 65 features) | 0.99996 | 0.99835 | 0.9594 | 0.9884 | 0.9321 |
| `-name` | 0.99978 | 0.99244 | 0.9363 | 0.9912 | 0.8872 |
| `-legal_form` | 0.99996 | 0.99842 | 0.9588 | 0.9878 | 0.9315 |
| `-jurisdiction` | 0.99986 | 0.99608 | 0.9525 | 0.9752 | 0.9309 |
| `-city` | 0.99989 | 0.99325 | 0.9570 | 0.9840 | 0.9315 |
| `-address` | 0.99993 | 0.99712 | 0.9595 | 0.9878 | 0.9327 |
| `-date` | 0.99991 | 0.99720 | 0.9576 | 0.9859 | 0.9309 |
| `-registry_ref` | 0.99995 | 0.99783 | 0.9594 | 0.9891 | 0.9315 |
| `-retrieval` | 0.99993 | 0.99732 | 0.9591 | 0.9878 | 0.9321 |
| `-record_flags` | 0.99996 | 0.99856 | 0.9603 | 0.9897 | 0.9327 |

## 4. Nested CV Stability Across Seeds (Phase 8)

- Seed 42: mean F1 = `0.9600` (std `0.0070`)
- Seed 123: mean F1 = `0.9601` (std `0.0079`)
- Seed 999: mean F1 = `0.9596` (std `0.0052`)
- Across 3 seeds: mean = `0.9599`, range = `[0.9596, 0.9601]`


## 5. Final Settings Validation & Linux Codespace Run

- **Candidate recall** (`cap_per_a=15, c3_topk=8, min_df=5, max_df=0.03, min_sim=0.20`): `1,535 / 1,649 = 0.9309`.
- **Nested 5-fold CV (3 seeds, `max_iter=80` Stage 1 + retrained Stage 2)**:
  - Seed 42: `P=0.9909, R=0.9267, F1=0.9577`
  - Seed 123: `P=0.9908, R=0.9283, F1=0.9585`
  - Seed 999: `P=0.9908, R=0.9285, F1=0.9586`
  - **3-seed mean**: `P=0.9909, R=0.9278, F1=0.9583` (range `[0.9577, 0.9586]`).
- **Blanked `registry_ref` (raw input, incl. blocking)**: `P=0.9961, R=0.9236, F1=0.9585` (`TP=1523, FP=6`).
- **Linux x86_64 verification (GitHub Codespace, Python 3.12.3, `taskset -c 0`)**: **`39.0s` real**, `check_format.py` OK (`30,306` pairs).

- **Blanked `registry_ref` candidate recall (raw input)**: `1,523 / 1,649 = 0.9236` (`F1 = 0.9585`, `P = 0.9961`, `R = 0.9236`).
- **In-fold map learning nested CV (Seed 42)**: `P = 0.9896, R = 0.9279, F1 = 0.9578` (difference `+0.0001` vs Seed 42 global maps `0.9577`, `-0.0005` vs 3-seed mean `0.9583`).
- **Linux x86_64 Codespace verification (1 pinned core, offline `wheels/`)**:
  - Python `3.12.3`: `39.0 s` real, `30,306` pairs, `check_format.py` OK
  - Python `3.11.18`: `44.6 s` real, `30,306` pairs, `check_format.py` OK
  - Python `3.10.22`: `45.7 s` real, `30,306` pairs, `check_format.py` OK
  - Sorted outputs are byte-identical across all three Python versions.

## 6. Clean-Machine Install & Time-Guard Levels (`TIME_BUDGET_SEC=80.0`)

- **Clean Codespace install**: `pip --target` took `~20 s` (total `65–69 s`); direct `zipfile` unpack took `7 s` (clean total `~55 s` without guard, `48 s` when `55 s` guard fired at `31.95 s`).
- Default `TIME_BUDGET_SEC` raised from `55.0` to `80.0` (total from `run.sh` start, keeping 35%/55%/78% checkpoints) so clean Codespace runs do not trigger the guard.
- **Time-guard tightening levels** (measured on `sample_key.csv`, **in-sample** since models were trained on those rows; held-out nested-CV F1 is `0.9583`):
  - Normal (`cap=15, 5-model avg`, in-sample): `30,305` pairs, `TP=1,535, FP=6`, `P=0.9961, R=0.9309, F1=0.9624`
  - Guard Level 1 (`features_cap_10`: `cap=10, 5-model avg`, in-sample): `30,069` pairs, `TP=1,518, FP=6`, `P=0.9961, R=0.9206, F1=0.9568` (`-0.0056` F1)
  - Guard Level 2 (`features_cap_10 + stage1_single_model`: `cap=10`, single `m0`, in-sample): `30,044` pairs, `TP=1,518, FP=8`, `P=0.9948, R=0.9206, F1=0.9562` (`-0.0062` F1)
