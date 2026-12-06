# Problem A: The Reconciler — Two-Stage Gradient-Boosted Entity Resolution

An offline, single-core entity-resolution system built for the **Solvendo Internship 2026 Challenge (Problem A)**. Given two noisy, partially populated corporate registries of approximately 50,000 records each (`register_a.csv` and `register_b.csv`), the pipeline retrieves candidate pairs across multiple lexical and subword channels, extracts 65 domain-specific pairwise features, scores pairs with a two-stage `HistGradientBoostingClassifier` architecture incorporating bidirectional candidate-competition features, and emits matched entity pairs to `matches.csv` under a strict **90-second, 1-CPU-core, zero-network** runtime budget.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Problem Statement](#2-problem-statement)
3. [Dataset and Input Schema](#3-dataset-and-input-schema)
4. [System Architecture](#4-system-architecture)
5. [End-to-End Workflow](#5-end-to-end-workflow)
6. [Data Preprocessing and Normalization](#6-data-preprocessing-and-normalization)
7. [Candidate Generation and Blocking](#7-candidate-generation-and-blocking)
8. [Feature Engineering](#8-feature-engineering)
9. [Two-Stage ML Architecture](#9-two-stage-ml-architecture)
10. [Experiments, Iterations, and Engineering Decisions](#10-experiments-iterations-and-engineering-decisions)
11. [Validation and Leakage Prevention](#11-validation-and-leakage-prevention)
12. [Performance and Results](#12-performance-and-results)
13. [Runtime and Offline Deployment](#13-runtime-and-offline-deployment)
14. [How Our Previous Amazon MLL Challenge Experience Helped Us](#14-how-our-previous-amazon-mll-challenge-experience-helped-us)
15. [Project Structure](#15-project-structure)
16. [Installation and Execution](#16-installation-and-execution)
17. [Output Format](#17-output-format)
18. [Limitations](#18-limitations)
19. [Future Improvements](#19-future-improvements)
20. [Conclusion](#20-conclusion)

---

## 1. Project Overview

Record linkage across independent corporate registries requires balancing recall, precision, and computational tractability without relying on external APIs or pretrained neural embeddings. Comparing $50{,}000 \times 50{,}000 = 2.5 \times 10^9$ pairs directly on a single CPU core within 90 seconds is infeasible, while naive exact-key joins miss legitimate matches obscured by abbreviations, typos, transliterations, legal-form variations, and missing metadata.

This implementation solves the problem as a four-part pipeline:

1. **Structured Normalization ([`src/normalize.py`](src/normalize.py))**: Decomposes raw strings into canonical core names, extracted legal forms, alias-expanded tokens and cities, structured street/number sets, ambiguity-aware incorporation dates, and missingness indicators.
2. **Multi-Channel Deterministic Blocking ([`src/blocking.py`](src/blocking.py))**: Combines exact keys, IDF-weighted rare-token inverted indexes, and sparse character 3-gram TF-IDF retrieval in both directions (`A -> B` and `B -> A`), reducing 2.5 billion potential pairs to `742,983` candidates (`~14.9` per A record) while recovering `93.09%` of labeled true matches.
3. **Two-Stage Gradient-Boosted Scoring ([`src/features.py`](src/features.py), [`src/stage1.py`](src/stage1.py), [`src/stage2.py`](src/stage2.py))**: Scores each candidate pair independently using 65 engineered features (`Stage 1`), constructs 9 graph-level A-side and B-side competition features over the candidate neighborhood, and re-scores non-trivial pairs (`Stage 2`).
4. **Constrained Decision Layer & Self-Contained Runner ([`src/decide.py`](src/decide.py), [`src/pipeline.py`](src/pipeline.py), [`run.sh`](run.sh))**: Applies an F1-tuned probability threshold (`0.55`) and per-record match cap (`5`), enforces deterministic tie-breaking, safeguards wall-clock execution with an adaptive time guard, and runs offline on clean Linux `x86_64` environments using vendored wheels.

---

## 2. Problem Statement

### Entity Resolution Across Independent Registries

Entity resolution (record linkage) is the task of identifying which records across two databases refer to the same real-world legal entity when no shared primary key is guaranteed. Across independent national or commercial company registries, the same legal entity frequently appears under divergent surface forms:

- **Orthographic and lexical variation**: Punctuation (`N.V.` vs `NV`), ampersands (`&` vs `and`), case differences, diacritics, character transpositions, and word reordering.
- **Abbreviations and legal suffixes**: Domain abbreviations (`Inds.` vs `Industries`, `Bros.` vs `Brothers`, `Engg.` vs `Engineering`) and jurisdiction-specific legal forms (`Private Limited` vs `Pvt. Ltd.`, `Kabushiki Kaisha` vs `KK`, `Aktiengesellschaft` vs `AG`).
- **Incomplete, conflicting, or heterogeneous metadata**: High missingness in addresses, incorporation dates, and registration numbers; city abbreviations (`SIN` vs `Singapore`, `Munchen` vs `Munich`); mixed date precisions (`1992` vs `2 Jun 1992`); and ambiguous numeric dates (`04/12/2004` interpretable as either 4 December or 12 April).
- **Near-miss decoys (non-matches)**: Holding companies, regional subsidiaries, or distinct firms sharing a common prefix or exact core name across different jurisdictions (e.g., an entity registered in `FR` vs an unrelated entity with the same name in `AE`, or a parent company vs a division with extra rare tokens).
- **Non-bijective match structure**: Many records in Register A have **zero** counterparts in Register B (`36.80%` of sampled A rows), most matched records have **one** counterpart (`60.56%`), and a small fraction legitimately map to **two or three** records (`2.64%`), while occasional B records link to more than one A record.

### Why Retrieval, Scoring, Ranking, and Selection Must Be Separated

Treating entity resolution as a monolithic classifier fails at scale and under ambiguity. Each stage solves a distinct subproblem:

1. **Candidate generation (blocking)**: Optimizes **recall per candidate** under strict latency constraints, pruning ~99.97% of the Cartesian product using cheap indexable representations.
2. **Pairwise matching (`Stage 1`)**: Estimates the local similarity probability $p_1(a, b)$ of each candidate pair in isolation using rich string, token-IDF, and metadata agreement/conflict features.
3. **Candidate ranking and competition (`Stage 2`)**: Evaluates each pair *in context* relative to all competing candidates for the same `a` and the same `b` (score gaps, rival scores, local ranks). A pair with $p_1 = 0.65$ means something very different when it is the sole candidate for both `a` and `b` than when another candidate for `b` has $p_1 = 0.99$.
4. **Final match selection**: Converts calibrated contextual probabilities $p_2(a, b)$ into discrete set predictions optimized for global **F1**, respecting empirical multiplicity bounds without forcing matches onto unmatched entities.

---

## 3. Dataset and Input Schema

### Input Registers (`register_a.csv`, `register_b.csv`)

Each input file is a UTF-8 CSV with 7 string columns (`50,000` rows each on the provided dataset, all `record_id` values unique). Exploratory analysis ([`eda_report.md`](eda_report.md), generated by [`train/eda.py`](train/eda.py)) established the schema and missingness profile:

| Column | Description | Register A Missing % | Register B Missing % | Observed Characteristics |
|---|---|---:|---:|---|
| `record_id` | Unique row identifier (`A000000`, `B000000`) | `0.00%` | `0.00%` | 6-digit zero-padded suffix on provided data |
| `name` | Registered company name | `0.63%` | `0.65%` | Mixed case, punctuation, abbreviations, legal suffixes; ~0.64% empty |
| `jurisdiction` | 2-letter country/jurisdiction code | `8.29%` | `8.15%` | 10 codes observed (`JP, DE, AE, SG, BR, GB, US, NL, IN, FR`) |
| `city` | Registered city | `22.23%` | `22.23%` | Full names, historical aliases (`Bombay`), 3-letter codes (`SIN`, `ABU`) |
| `address_line` | Street/building address | `54.78%` | `55.02%` | High missingness; abbreviated street types (`Ind. Est.`, `Chmbrs`) |
| `incorporated` | Incorporation date | `37.80%` | `37.64%` | `YYYY-MM-DD`, `YYYY`, `D Mon YYYY`, `DD/MM/YYYY`, `MM/DD/YYYY`, `-`, `N/A` |
| `registry_ref` | Local registry reference | `71.87%` | `72.28%` | Register-prefixed strings; ~72% empty |

### Training Ground Truth (`sample_key.csv`)

`sample_key.csv` provides complete ground-truth B matches for a representative sample of `2,500` records from Register A (`2,569` CSV rows):

- **Total positive pairs**: `1,649` (spanning `1,647` unique B records).
- **Match multiplicity per sampled A record**:
  - `0` matches: `920` records (`36.80%`) — represented in `sample_key.csv` with an empty `b_record_id`.
  - `1` match: `1,514` records (`60.56%`).
  - `2` matches: `63` records (`2.52%`).
  - `3` matches: `3` records (`0.12%`).
- **B-to-A multiplicity**: `2` B records (`B001094`, `B018762`) each appear under `2` distinct A records, yielding `2,498` connected components across the `2,500` sampled A entities.

---

## 4. System Architecture

```mermaid
flowchart TD
    A0["Input CSVs: register_a.csv & register_b.csv"] --> A1["io_utils.py: Load all columns as strings, preserve leading zeros & empties"]
    A1 --> N1["normalize.py: NFKD accent strip, casefold, '&' to 'and', punctuation clean"]
    N1 --> N2["normalize.py: Canonical legal suffix extraction + token & city alias maps"]
    N2 --> N3["normalize.py: Address number/street split, ambiguous date parse, ref body, flags"]

    N3 --> B0["blocking.py: Bidirectional Candidate Generation"]
    B0 --> C1["Channel 1: Exact keys (name_core|jur, capped name_core, capped ref_body)"]
    B0 --> C2["Channel 2: Rare-token inverted index (df <= 400, top 3 IDF tokens, fwd + rev)"]
    B0 --> C3["Channel 3: Char 3-gram TF-IDF sparse top-8 (min_df=5, max_df=0.03, fwd + rev)"]

    C1 --> U1["Int64 key union, deduplication, sparse char3_cos backfill"]
    C2 --> U1
    C3 --> U1
    U1 --> U2["Deterministic lexsort (a_idx, best_rank, -char3_cos, b_idx) & cap at 15 per A"]

    U2 --> F1["features.py: 65 float32 pairwise features (string, IDF, metadata, ranks, flags)"]
    F1 --> S1["stage1.py: HistGradientBoosting m0 prefilter (p0 >= 0.001) + 5-fold ensemble -> p1"]

    S1 --> CF["stage2.py: Full-candidate A-side & B-side competition features (9 features + p1)"]
    CF --> S2F["Filter pairs with p1 >= 0.01 (p1 < 0.01 assigned p2 = 0.0)"]
    S2F --> S2["stage2.py: 5-fold HistGradientBoosting ensemble -> p2"]

    S2 --> D1["decide.py: Threshold p2 >= 0.55, per-A cap <= 5, deterministic sort"]
    D1 --> O1["io_utils.py: Write headerless UTF-8 matches.csv (a_record_id,b_record_id)"]
```

### Module Responsibilities

| Module | Role in Pipeline |
|---|---|
| [`src/io_utils.py`](src/io_utils.py) | Encoding-resilient CSV reader (`utf-8-sig`, `utf-8`, `latin-1`) forcing `dtype=str` with `na_filter=False`, and headerless `\n`-terminated `matches.csv` writer. |
| [`src/normalize.py`](src/normalize.py) | Pure field-normalization functions and batch `normalize_dataframe` producing core names, canonical legal forms, mapped tokens/cities, address number/street sets, dual-candidate dates, cleaned references, and missingness/formatting flags. |
| [`src/blocking.py`](src/blocking.py) | Corpus-wide token IDF calculation, three retrieval channels (exact, rare-token inverted index, chunked char 3-gram TF-IDF), 64-bit integer pair union, missing cosine backfill, deterministic `np.lexsort` ranking, and per-A candidate capping. |
| [`src/features.py`](src/features.py) | Vectorized and C++-backed (`rapidfuzz`) extraction of `65` `float32` pairwise features across 9 semantic families. |
| [`src/stage1.py`](src/stage1.py) | Loads `artifacts/stage1.pkl` and computes Stage 1 probabilities `p1` using `fold_models[0]` prefiltering (`p0 >= 0.001`) followed by 5-fold ensemble averaging on surviving candidates. |
| [`src/stage2.py`](src/stage2.py) | Vectorized `np.lexsort` group aggregation (`_group_stats`) computing 9 A-side and B-side competition features over the full candidate graph, filtering `p1 >= 0.01`, and scoring with the 5-fold Stage 2 ensemble (`artifacts/stage2.pkl`). |
| [`src/decide.py`](src/decide.py) | Applies `threshold` (`0.55`), optional B-ownership (`false`), and `cap_per_a` (`5`) from `artifacts/threshold.json`, breaking score ties deterministically and sorting output pairs canonically by `(a_id, b_id)`. |
| [`src/pipeline.py`](src/pipeline.py) | End-to-end inference orchestrator, stage timer, and adaptive three-checkpoint wall-clock time guard (`TIME_BUDGET_SEC=80.0`). |

---

## 5. End-to-End Workflow

 During inference (`./run.sh register_a.csv register_b.csv matches.csv`), no model fitting or threshold tuning occurs:

1. **Environment bootstrap (`run.sh`)**: Sets `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, and `PYTHONDONTWRITEBYTECODE=1`; records `RUN_START_EPOCH`; selects a supported Python (`3.10–3.12`); and verifies or unpacks offline dependencies from `wheels/pyXYZ` into `.deps/pyXYZ`.
2. **Artifact loading (`pipeline.py`)**: Loads `artifacts/token_maps.json`, `artifacts/stage1.pkl`, `artifacts/stage2.pkl`, and `artifacts/threshold.json`.
3. **Ingestion & normalization**: Reads both CSVs strictly as strings and normalizes all 7 fields into parallel arrays/lists (`~1.12 s` on macOS `arm64`).
4. **Blocking**: Recomputes corpus token IDF and character 3-gram TF-IDF weights over the combined input registers at runtime (storing zero dataset-specific vocabulary in artifacts) and emits up to `15` ranked B candidates per A record (`742,983` pairs on the 50k×50k dataset).
5. **Pairwise feature extraction**: Builds the `(N_cands, 65)` `float32` feature matrix `X`.
6. **Stage 1 & Stage 2 scoring**: Evaluates `Stage 1` to obtain `p1`, computes full-graph competition features `X2` of shape `(N_cands, 10)`, filters `p1 >= 0.01`, and predicts contextual match probabilities `p2`.
7. **Decision & serialization**: Keeps pairs with `p2 >= 0.55` (up to `5` per A record), deduplicates and canonically sorts `(a_record_id, b_record_id)`, and writes headerless `matches.csv`.

---

## 6. Data Preprocessing and Normalization

Normalization in [`src/normalize.py`](src/normalize.py) is designed around a key principle: **canonicalize surface noise while preserving discriminative structural signals as separate fields rather than erasing them.** All examples below are **illustrative** to demonstrate transformation behavior.

### Company Name Pipeline (`normalize_name`)

1. **Formatting flag capture**: Before lowercasing, `is_all_caps` records whether the raw string is uppercase, preserving formatting metadata.
2. **Unicode NFKD & accent removal (`strip_accents_and_casefold`)**: Applies `unicodedata.normalize("NFKD", s)` (with a fast `.isascii()` short-circuit), strips combining marks (`Mn`), and casefolds (*illustrative*: `"Société Générale"` $\rightarrow$ `"societe generale"`).
3. **Ampersand & punctuation normalization (`clean_punctuation`)**: Replaces `&` with `" and "`, converts `. , ; : ' " ( ) / -` to spaces, and collapses whitespace (*illustrative*: `"A.B. & Co., Ltd."` $\rightarrow$ `"a b and co ltd"`).
4. **Canonical legal suffix extraction (`extract_legal_form`)**: Matches 22 ordered regex rules (`LEGAL_SUFFIX_RULES`, longest multi-word rules first) at the end of `name_norm`, **removing** the suffix from the core name and storing its canonical class (`pvt_ltd`, `pte_ltd`, `co_ltd`, `kk`, `nv`, `bv`, `sarl`, `srl`, `sa`, `ag`, `gmbh`, `fze`, `llc`, `llp`, `ltda`, `plc`, `ltd`, `inc`, `corp`, `co`, `pvt`, `pte`) in `legal_form`.
   - *Why separate instead of delete?* Leaving `"private limited"` inside the name inflates character and token similarity between completely unrelated Indian companies, while deleting it outright loses the signal that `"Acme Ltd"` vs `"Acme Inc"` have conflicting legal structures.
5. **Stopword removal & token alias expansion**: Drops `"the"` (`STOPWORDS`) and maps domain abbreviations via `token_map` (`artifacts/token_maps.json`, containing 26 standard business abbreviations plus 4 learned from aligned training pairs in [`train/learn_maps.py`](train/learn_maps.py): `chem` $\rightarrow$ `chemicals`, `elec` $\rightarrow$ `electronics`, `ent` $\rightarrow$ `enterprises`, `import` $\rightarrow$ `imports`), setting `has_abbrev_token = 1` whenever an expansion fires.
6. **Derived representations**: Emits `name_norm`, `name_core`, `tokens_core`, `legal_form`, `initials` (first characters of core tokens for acronym checks, e.g., *illustrative* `"international business machines"` $\rightarrow$ `"ibm"`), and `n_core_tokens`.

### Metadata Normalization

- **Jurisdiction (`normalize_jurisdiction`)**: Strips whitespace and uppercases (`" de "` $\rightarrow$ `"DE"`). Empty strings remain `""` (`missing_jur = 1`).
- **City (`normalize_city`)**: Strips accents/punctuation, casefolds, and maps aliases via `city_map` (`artifacts/token_maps.json`: 6 historical/exonym seeds such as `bombay` $\rightarrow$ `mumbai` and `munchen` $\rightarrow$ `munich`, plus 27 3-letter code expansions learned from training pairs such as `sin` $\rightarrow$ `singapore`, `abu` $\rightarrow$ `abu dhabi`, `rio` $\rightarrow$ `rio de janeiro`).
- **Address (`normalize_address`)**: Normalizes text, expands 18 street/building abbreviations (`ADDR_ABBREV_MAP`, e.g., `st` $\rightarrow$ `street`, `ind` $\rightarrow$ `industrial`, `est` $\rightarrow$ `estate`, `chmbrs` $\rightarrow$ `chambers`), and partitions tokens into **numeric/alphanumeric building identifiers** (`addr_nums`, e.g., `{"241"}`) and **street-name tokens** (`addr_streets`) so two businesses at `"12 Main Street"` and `"99 Main Street"` trigger a house-number conflict despite high string similarity.
- **Incorporation Date (`parse_date`)**: Treats `""`, `"-"`, `"N/A"`, `"NA"`, `"null"`, and `"none"` as missing (`precision = "none"`). Parses `YYYY` (`precision = "year"`), ISO `YYYY-MM-DD`, text months (`21 Jun 1956`, `Jun 21, 1956`), and slash dates `a/b/YYYY` (`precision = "full"`). When `1 <= a <= 12`, `1 <= b <= 12`, and `a != b` (*illustrative*: `04/12/2004`), stores **both** `(month=12, day=4)` and `(month=4, day=12)` so cross-format comparisons neither discard valid matches nor hallucinate conflicts.
- **Registry Reference (`normalize_registry_ref`)**: Strips non-alphanumerics, uppercases (`ref_clean`), and strips any leading alphabetic prefix via `lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")` to expose `ref_body`, preserving leading zeros (`"A0012345"` $\rightarrow$ `ref_body = "0012345"`).
- **No imputation of missing values**: Empty fields are never filled with defaults; every missing attribute sets an explicit `missing_*` bit so absence of evidence is distinguished from conflicting evidence.

---

## 7. Candidate Generation and Blocking

### Why Blocking Sets the Performance Ceiling

Evaluating 65 pairwise features across $50{,}000 \times 50{,}000 = 2.5 \times 10^9$ pairs would take hours on a single CPU core. Blocking restricts evaluation to a sparse candidate graph. However, this introduces an irreversible constraint: **any true positive pair omitted by candidate generation becomes a permanent false negative that no downstream classifier can recover.**

To maximize recall without blowing up candidate volume, [`src/blocking.py`](src/blocking.py) combines three complementary retrieval channels.

### Retrieval Channels

#### Channel 1: Exact Normalized Keys (`_channel1_exact`)
- **Intuition**: Instantly captures clean or canonicalized matches with zero fuzzy-search overhead.
- **Mechanism**: Hash-table lookups over three keys (skipping empty strings):
  1. `name_core + "|" + jurisdiction` (when both present, fan-out cap $\le 20$ in B).
  2. `name_core` alone (only when group size $\le 10$ in A and $\le 10$ in B, preventing combinatorial blow-up on generic names).
  3. `ref_body` (numeric suffix of `registry_ref`, fan-out cap $\le 5$ in B).
- **Strengths & Limitations**: Recovers `82.60%` (`1,362 / 1,649`) of labeled matches in milliseconds, including renamed entities that share a `ref_body`, but fails on any typo, unmapped abbreviation, or extra/missing word.

#### Channel 2: Bidirectional Rare-Token Inverted Index (`_channel2_rare_tokens`)
- **Intuition**: Two company names sharing a distinctive, high-IDF word (even when other words are reordered, abbreviated, or dropped) are strong candidates.
- **Mechanism**: Recomputes smooth token IDF $\log\frac{N + 1}{\text{df}(t) + 1} + 1$ over all 100k rows per run. Builds an inverted index for tokens with $\text{df}(t) \le 400$. For each source record, selects up to `3` rarest tokens ordered deterministically by `(-idf[t], t)`, accumulates shared-token IDF weights against target records, and retains the top `15` hits ordered by `(-score, dst_idx)`. Executed both **forward (`A -> B`)** and **reverse (`B -> A`)**.
- **Strengths & Limitations**: Recovers word-order inversions and multi-token additions/deletions, but misses single-character typos inside the rare token itself or names composed exclusively of high-frequency words ($\text{df} > 400$).

#### Channel 3: Bidirectional Character 3-Gram TF-IDF (`TfidfVectorizer` + `_sparse_topk`)
- **Intuition**: Subword character trigrams (`char_wb`) tolerate character swaps, deletions, suffixes, and unmapped abbreviations where whole-token lookups fail.
- **Mechanism**: Fits `TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 3), min_df=5, max_df=0.03, sublinear_tf=True, dtype=np.float32)` over all A and B `name_core` strings (falling back to `min_df=1, max_df=1.0` if $< 200$ documents). Computes sparse matrix products `X_a[start:end] @ X_b.T` in chunks of `2,000` rows in both `A -> B` and `B -> A` directions, keeping up to `top_k = 8` neighbors per row with cosine similarity $\ge 0.20$ via deterministic `np.lexsort((row_idx, -row_val))`.
- **Strengths & Limitations**: Highest single-channel recall (`91.87%`, `1,515 / 1,649`), recovering heavy spelling noise, at the cost of being the dominant runtime stage (`~8.6–15.6 s` on macOS).

### Union, Deduplication, Ranking, and Deterministic Capping

1. **64-bit integer union**: Candidate pairs `(a_idx, b_idx)` from all 5 directional streams (`C1`, `C2_fwd`, `C2_rev`, `C3_fwd`, `C3_rev`) are encoded as `a_idx * n_b + b_idx` (`int64`) and deduplicated with `np.unique`.
2. **Attribute mapping & cosine backfill**: Per-channel hit bits and minimum ranks are mapped onto the deduplicated array via `np.searchsorted`. Any pair retrieved only by Channel 1 or Channel 2 has its exact `char3_cos` backfilled via vectorized sparse dot product `X_a[a].multiply(X_b[b]).sum(axis=1)`.
3. **Deterministic per-A cap (`cap_per_a = 15`)**: Candidates are ordered within each `a_idx` by `best_rank` ascending (`min(c1_rank, c2_rank, c3_rank)`), then `-char3_cos` ascending (highest cosine first), with `b_idx` ascending as a strict tie-breaker (`np.lexsort((b_idx, -char3_cos, best_rank, a_idx))`). Retaining the top `15` per A record yields **`742,983` total candidates** (`99.97%` reduction of $2.5 \times 10^9$).

### Verified Blocking Recall and Miss Breakdown

On the `1,649` positive pairs in `sample_key.csv` (`VERIFIED`, [`EXPERIMENTS.md`](EXPERIMENTS.md)):

| Channel / Metric | Positive Hits (of 1,649) | Candidate Recall |
|---|---:|---:|
| Channel 1 (Exact keys, post-cap) | `1,362` | `82.60%` |
| Channel 2 (Rare-token IDF, post-cap) | `336` | `20.38%` |
| Channel 3 (Char 3-gram TF-IDF, post-cap) | `1,515` | `91.87%` |
| **Union (all 3 channels, `cap_per_a = 15`)** | **`1,535`** | **`93.09%`** |

Inspection of the **`114` missed positive pairs** shows why retrieval imposes an `~0.931` recall ceiling:
- **`9` pairs**: Empty `name` on A or B without a shared `registry_ref`.
- **`71` pairs**: Completely different/renamed company names (`fuzz.token_set_ratio < 50`) without a shared `registry_ref` — unreachable by any lexical blocker without generating excessive Country×City Cartesian candidates.
- **`34` pairs**: Partial lexical overlap pruned by `df <= 400`, `max_df = 0.03`, `min_sim = 0.20`, or the `cap_per_a = 15` budget tradeoff.

---

## 8. Feature Engineering

[`src/features.py`](src/features.py) transforms each candidate pair `(a_idx, b_idx)` into a **65-dimensional `float32` feature vector** (`FEATURE_NAMES`).

### Complete 65-Feature Inventory by Family

| Family | Count | Exact Feature Names in `FEATURE_NAMES` | Purpose & Design Rationale |
|---|---:|---|---|
| **1. Fuzzy & Character String Similarity** | 6 | `ratio`, `partial_ratio`, `token_sort_ratio`, `token_set_ratio`, `jaro_winkler`, `char3_cosine` | Captures edit distance (`ratio`), substring containment (`partial_ratio`), word-order invariance (`token_sort_ratio`, *illustrative*: `"Reliance Industries"` vs `"Industries Reliance"` $\rightarrow 100$), subset overlap (`token_set_ratio`), prefix-weighted character similarity (`jaro_winkler`), and corpus-IDF-weighted subword similarity (`char3_cosine`). |
| **2. Token Overlap, Coverage & Extra-Token Penalties** | 8 | `idf_overlap_a`, `idf_overlap_b`, `fuzzy_cov_a`, `fuzzy_cov_b`, `extra_tokens_a`, `extra_tokens_b`, `extra_idf_a`, `extra_idf_b` | Asymmetric IDF coverage ($\sum_{t \in A \cap B}\text{IDF}(t) / \sum_{t \in A}\text{IDF}(t)$), fuzzy token coverage (unmatched tokens paired at `fuzz.ratio >= 85`), and **unmatched rare-token counts/IDF sums**. Crucial for separating parent vs subsidiary decoys (*illustrative*: `"Tata Steel"` vs `"Tata Steel Long Products"`, where `"long"` and `"products"` produce high `extra_idf_b`). |
| **3. Structural Name Signals** | 6 | `prefix_relation`, `acronym_match`, `compact_equal`, `n_tokens_a`, `n_tokens_b`, `len_diff` | Detects strict token-prefix containment (`prefix_relation`), initialisms (`acronym_match`, e.g., `initials` matching a compact name of length $\ge 2$), compound-word spacing splits (`compact_equal`, *illustrative*: `"north star"` vs `"northstar"`), token counts, and length delta. |
| **4. Legal-Form Agreement** | 3 | `legal_agree`, `legal_conflict`, `legal_missing` | Compares extracted canonical `legal_form` (`pvt_ltd`, `gmbh`, `kk`, etc.). Distinguishes agreement (`1,0,0`), conflict (`0,1,0`), and missing suffix (`0,0,1`). |
| **5. Jurisdiction Agreement** | 3 | `jur_agree`, `jur_conflict`, `jur_missing` | Compares normalized jurisdiction codes without encoding country IDs directly (preventing country memorization). Strongly penalizes cross-border homonyms when `jur_conflict = 1` while keeping `jur_missing = 1` neutral. |
| **6. City Agreement** | 4 | `city_agree`, `city_conflict`, `city_missing`, `city_ratio` | `city_agree = 1` if normalized cities match or one is a prefix of the other (both lengths $\ge 3$, avoiding false 4-char prefix collisions such as `"san francisco"` vs `"san diego"`). `city_ratio` defaults to `-1.0` when either is empty. |
| **7. Address Similarity** | 5 | `addr_ratio`, `addr_number_agree`, `addr_number_conflict`, `addr_street_overlap`, `addr_missing` | Separates building/house number intersection (`addr_number_agree` vs `addr_number_conflict`) from normalized street-token Jaccard-like overlap (`|sta & stb| / max(|sta|, |stb|)`); `addr_ratio = -1.0` when missing. |
| **8. Incorporation Date Compatibility** | 5 | `date_year_agree`, `date_year_conflict`, `date_full_agree`, `date_full_conflict`, `date_missing` | Treats year-only dates as compatible with full dates sharing the same year (`date_year_agree = 1`, `date_full_conflict = 0`). Full dates match via `_dates_match_full` if **any** `(month, day)` interpretation of ambiguous `DD/MM` vs `MM/DD` dates agrees. |
| **9. Registry Reference Agreement** | 2 | `ref_both_present`, `ref_equal` | `ref_both_present = 1` when both records have non-empty `registry_ref`; `ref_equal = 1` when their leading-letter-stripped `ref_body` strings match. |
| **10. Retrieval Channel & Rank Signals** | 9 | `c1_hit`, `c2_fwd_hit`, `c2_rev_hit`, `c3_fwd_hit`, `c3_rev_hit`, `c2_rank`, `c3_rank`, `best_rank`, `n_channels_hit` | Encodes which retrieval channels proposed the pair (`999` sentinel rank if absent) and how many distinct channel families agreed (`n_channels_hit`). |
| **11. Record Formatting & Missingness Flags** | 14 | `is_all_caps_a`, `is_all_caps_b`, `has_abbrev_a`, `has_abbrev_b`, `missing_jur_a`, `missing_jur_b`, `missing_city_a`, `missing_city_b`, `missing_addr_a`, `missing_addr_b`, `missing_date_a`, `missing_date_b`, `missing_ref_a`, `missing_ref_b` | Gives tree splits explicit context on record completeness and casing/abbreviation noise so missing fields are never conflated with mismatches. |

### Why Missingness Indicators Matter for Tree Ensembles

In corporate registries where `55%` of addresses and `72%` of registry references are empty, imputing `0.0` for `city_ratio` or `addr_ratio` would make missing fields indistinguishable from completely dissimilar strings (`fuzz.ratio = 0.0`). Setting `-1.0` for missing string ratios alongside explicit `*_missing` indicator columns allows `HistGradientBoostingClassifier` to route missing-metadata pairs down name-and-date branches while routing populated-metadata pairs down stricter multi-field verification branches.

---

## 9. Two-Stage ML Architecture

This system is a **two-stage gradient-boosted decision tree architecture** built with `scikit-learn`'s `HistGradientBoostingClassifier` (not a neural network, transformer, or embedding model).

### Stage 1: Independent Pairwise Scorer ([`src/stage1.py`](src/stage1.py), [`train/train_stage1.py`](train/train_stage1.py))

- **Role**: Estimates $p_1(a, b) = P(\text{match} \mid \mathbf{x}_{ab})$ from the 65 local pair features alone, compressing high-dimensional lexical and metadata interactions into a calibrated scalar score and filtering out obvious non-matches.
- **Training procedure**: Trained on candidate pairs generated for the `2,500` labeled A rows in `sample_key.csv` (`37,229` pairs) using 5-fold `GroupKFold` grouped by `a_record_id`.
- **Two-speed inference prefilter**: Scoring all 5 fold models across `742,983` pairs on a single CPU core was the primary runtime bottleneck in early iterations. In [`src/pipeline.py`](src/pipeline.py), `predict_stage1` evaluates `fold_models[0]` across all candidates first (`~1.67 s` on macOS) and runs `fold_models[1..4]` **only** on candidates with `p0 >= 0.001` (`38,020 / 742,983` pairs, `~5.1%`), averaging all 5 models on every non-trivial candidate while cutting Stage 1 wall time by over 4×.

### Stage 2: Bidirectional Competition Scorer ([`src/stage2.py`](src/stage2.py), [`train/train_stage2.py`](train/train_stage2.py))

- **Why Stage 1 alone is insufficient**: `Stage 1` scores `(a, b)` in isolation. If company `a` ("Apex Holdings") has two candidates in B — `b_1` ("Apex Holdings", same city, $p_1 = 0.97$) and `b_2` ("Apex Holdings", missing city, $p_1 = 0.62$) — or if `b_2` already has a much stronger match `a_9` ($p_1 = 0.99$), independent thresholding either admits `b_2` as a false positive or raises the global threshold and hurts recall on genuinely sparse records.
- **Competition feature construction (`compute_competition_features`)**: Computed via vectorized `np.lexsort` and prefix sums (`_group_stats`) over the **entire `742,983`-pair candidate graph** *before* dropping low-`p1` pairs, capturing rivals across all 50,000 A and 50,000 B records:

| Index | Feature Name | Scope | Definition |
|---:|---|---|---|
| 0 | `p1` | Pair | Stage 1 predicted match probability $p_1(a, b)$ |
| 1 | `b_best_other` | B-side | Highest $p_1(a', b)$ among all *other* A rows $a' \neq a$ competing for `b` (`0.0` if none) |
| 2 | `b_gap` | B-side | Margin over best B-side rival: `p1 - b_best_other` |
| 3 | `b_rank` | B-side | 1-based rank of `a` among all A candidates for `b` (sorted by `-p1`) |
| 4 | `b_n_high` | B-side | Count of A candidates for `b` with $p_1 \ge 0.5$ |
| 5 | `a_rank` | A-side | 1-based rank of `b` among all B candidates for `a` (sorted by `-p1`) |
| 6 | `a_top` | A-side | Highest $p_1(a, b')$ among all B candidates for `a` |
| 7 | `a_gap` | A-side | Margin relative to `a`'s top candidate: `p1 - a_top` (`0.0` for rank 1, $\le 0$ otherwise) |
| 8 | `a_n_high` | A-side | Count of B candidates for `a` with $p_1 \ge 0.5$ |
| 9 | `a_second` | A-side | Second-highest $p_1$ for `a` (`0.0` if only 1 candidate) |

- **Candidate pruning & Stage 2 scoring**: Pairs with `p1 < 0.01` are assigned `p2 = 0.0` directly; pairs with `p1 >= 0.01` are scored by averaging the 5 fold `HistGradientBoostingClassifier` models in `artifacts/stage2.pkl`. Because `sample_key.csv` contains legitimate 1-to-2 and 1-to-3 matches (and 2 B records shared across A records), competition is learned *softly* by Stage 2 rather than enforced via hard 1-to-1 bipartite matching.

### Verified Model Hyperparameters & Decision Settings

| Component | Source File | Configuration |
|---|---|---|
| **Stage 1 Classifier** | [`train/train_stage1.py`](train/train_stage1.py) | `HistGradientBoostingClassifier(max_depth=6, learning_rate=0.12, max_iter=80, l2_regularization=1.0, early_stopping=True)` — 5 fold models |
| **Stage 1 Prefilter** | [`src/pipeline.py`](src/pipeline.py) | `prefilter_thr = 0.001` on `fold_models[0]` before 5-model averaging |
| **Stage 2 Filter** | [`src/stage2.py`](src/stage2.py) | `p1_min = 0.01` (after computing competition features on full candidate graph) |
| **Stage 2 Classifier** | [`train/train_stage2.py`](train/train_stage2.py) | `HistGradientBoostingClassifier(max_depth=4, learning_rate=0.06, max_iter=200, l2_regularization=2.0, early_stopping=True)` — 5 fold models |
| **Decision Layer** | [`artifacts/threshold.json`](artifacts/threshold.json) | `threshold = 0.55`, `enforce_b_ownership = false`, `cap_per_a = 5`, deterministic sort |

---

## 10. Experiments, Iterations, and Engineering Decisions

All experimental iterations are recorded in [`EXPERIMENTS.md`](EXPERIMENTS.md), [`AUDIT.md`](AUDIT.md), and [`FINAL_AUDIT.md`](FINAL_AUDIT.md). Below is the engineering progression, clearly distinguishing evaluation regimes.

### 1. Blocking Cap & Subword Pruning Trade-Offs (Out-of-Sample Recall vs Latency)

Initial blocking (`c3_topk = 10, cap_per_a = 30, min_df = 3, max_df = 0.05, min_sim = 0.15`) generated `1,307,964` candidates (`0.9388` recall, `1,548 / 1,649`), but pushed single-core Linux `x86_64` execution to `78.7 s` (`80.6 s` real) — dangerously close to the `90 s` limit.

| Blocking Setting (`c3_topk`, `cap_per_a`) | Candidate Count | Candidate Recall (`sample_key.csv`) | Decision |
|---|---:|---:|---|
| `c3_topk = 10, cap = 30` (`min_df=3, max_df=0.05`) | `1,307,964` | `1,548 / 1,649` (`0.9388`) | Replaced (too slow on 1-core Linux) |
| `c3_topk = 10, cap = 15` | `743,651` | `1,544 / 1,649` (`0.9363`) | Tested |
| `c3_topk = 6, cap = 15` | `742,148` | `1,542 / 1,649` (`0.9351`) | Tested |
| `c3_topk = 5, cap = 12` | `593,827` | `1,536 / 1,649` (`0.9315`) | Rejected (unnecessary recall loss) |
| **`c3_topk = 8, cap = 15` (`min_df=5, max_df=0.03, min_sim=0.20`)** | **`742,983`** | **`1,535 / 1,649` (`0.9309`)** | **Retained** (-43% candidates, ~2× faster C3) |

### 2. Stage 1 Runtime Optimization (Out-of-Fold Validation)

On a single Linux x86_64 vCPU, running 5 `HistGradientBoostingClassifier` models (`max_iter = 300`, `128–292` trees per fold) across `1.31M` rows took `~29.5 s` due to cache-bound tree traversal. Two changes resolved this without degrading accuracy:
- **Model 0 prefiltering (`p0 >= 0.0005` / `0.001`)**: Kept `100%` of in-candidate positive pairs (`1,548 / 1,548` on the `1.31M` cache) while skipping models `1..4` on `~95–97%` of candidates.
- **Tree count reduction (`max_iter = 300, lr = 0.08` $\rightarrow$ `max_iter = 80, lr = 0.12`)**: Reduced tree evaluations per model by >2× while preserving Stage 1 OOF F1 (`0.9594` $\rightarrow$ `0.9597` on the `1.31M` cache) and dropping Stage 1 + 2 inference to `~2.44 s` on macOS.

### 3. Stage 1 Feature-Group Ablations (Historical OOF on `cap = 30` Cache, [`train/audit_experiments.py`](train/audit_experiments.py))

To verify that Stage 1's high `ROC-AUC` (`0.99996` on the ~41:1 negative-to-positive candidate set) reflected genuine multi-field signal rather than target or key leakage, each feature family was ablated out-of-fold (`REPORTED` historical experiment on the `1,307,964`-candidate cache, including blocker misses in recall):

| Feature Group Removed | Stage 1 OOF ROC-AUC | Stage 1 OOF PR-AUC | End-to-End OOF F1 | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| None (All 65 features) | `0.99996` | `0.99835` | `0.9594` | `0.9884` | `0.9321` |
| `-name` (20 features) | `0.99978` | `0.99244` | `0.9363` | `0.9912` | `0.8872` |
| `-jurisdiction` (3 features) | `0.99986` | `0.99608` | `0.9525` | `0.9752` | `0.9309` |
| `-city` (4 features) | `0.99989` | `0.99325` | `0.9570` | `0.9840` | `0.9315` |
| `-date` (5 features) | `0.99991` | `0.99720` | `0.9576` | `0.9859` | `0.9309` |
| `-legal_form` (3 features) | `0.99996` | `0.99842` | `0.9588` | `0.9878` | `0.9315` |
| `-retrieval` (9 features) | `0.99993` | `0.99732` | `0.9591` | `0.9878` | `0.9321` |
| `-registry_ref` (4 features) | `0.99995` | `0.99783` | `0.9594` | `0.9891` | `0.9315` |
| `-address` (5 features) | `0.99993` | `0.99712` | `0.9595` | `0.9878` | `0.9327` |
| `-record_flags` (12 flags) | `0.99996` | `0.99856` | `0.9603` | `0.9897` | `0.9327` |

Name features drive recall (`-0.0449` recall drop when removed), while jurisdiction and city features primarily protect precision (`-0.0132` and `-0.0044` precision drops when removed).

### 4. `registry_ref` Audit & City-Prefix Bug Fix

- **`registry_ref` audit**: On `sample_key.csv`, stripping leading letters (`A`/`B`) yielded `142 / 142` exact numeric matches with `0` false positives. Because the problem statement noted references may differ across unseen files, we tested both retraining without `registry_ref` (`OOF F1 = 0.9609` vs `0.9610`) and **blanking `registry_ref` in both raw input CSVs before blocking and feature generation** under strictly held-out outer CV (`F1 = 0.9531`, `-0.0039` vs clean `0.9571`). We kept generic leading-letter stripping (`lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")`) because it recovers ~12–13 renamed entities when the pattern holds and degrades gracefully when absent.
- **`city_prefix4` collision fix**: Early code checked `cp4_a == cp4_b`, which falsely set `city_agree = 1` for distinct cities sharing 4 characters (*illustrative*: `"San Francisco"` vs `"San Diego"`). We replaced this in [`src/features.py`](src/features.py) with prefix containment (`ca_n.startswith(cb_n) or cb_n.startswith(ca_n)` for lengths $\ge 3$), verified by unit test in [`tests/test_leakage_and_determinism.py`](tests/test_leakage_and_determinism.py).

### 5. Offline Packaging & Deterministic Tie-Breaking

- **Direct `zipfile` wheel extraction**: Clean-machine runs using `pip install --target` spent `~20 s` in `pip` startup and bytecode compilation. Extracting `wheels/pyXYZ/*.whl` directly via Python's stdlib `zipfile.ZipFile` plus `PYTHONDONTWRITEBYTECODE=1` cut clean dependency setup to `~6–7 s`.
- **Strict determinism**: Replaced hash-order-dependent `set()` tie-breaking in `_channel2_rare_tokens` and `np.argpartition` tie-breaking in `_sparse_topk` with deterministic `(-score, idx)` / `np.lexsort` ordering and canonical `(a_id, b_id)` output sorting. Note: full `np.lexsort` in `_sparse_topk` added `~6.8 s` to blocking on macOS (and correspondingly more on 1-core Linux), which caused the `TIME_BUDGET_SEC=80.0` guard (`55%` checkpoint = `44.0 s` including wheel extraction) to fire on a clean Codespace run (`61.43 s` total).

---

## 11. Validation and Leakage Prevention

### Why Naive Two-Stage CV Leaks Validation Labels

In a two-stage stacked architecture, an insidious bug arises if `Stage 1` out-of-fold scores `oof_p1` are computed once across a 5-fold split `{F_0, ..., F_4}` and `Stage 2` is then cross-validated over that same `oof_p1` array:

- For outer validation fold $F_0$, `Stage 2` trains on rows in $F_1 \cup F_2 \cup F_3 \cup F_4$.
- However, `oof_p1` on $F_1$ was predicted by a `Stage 1` model trained on $F_0 \cup F_2 \cup F_3 \cup F_4$ — **which directly trained on the outer validation labels $F_0$!**
- Similarly, learning `token_maps.json` on all `2,500` rows before splitting, or running corruption/blanking tests using the final shipped `stage1.pkl`/`stage2.pkl` models (which trained on all `2,500` rows), contaminates held-out estimates.

### Final Leakage-Safe Protocol ([`train/nested_eval.py`](train/nested_eval.py))

We implemented a strictly isolated **5-fold outer × 5-fold inner nested cross-validation**, repeated genuinely end-to-end across **3 random seeds (`42`, `123`, `999`)**:

1. **Connected-component entity grouping (`build_connected_components`)**: Builds an undirected graph over all `2,500` sampled `a_record_id`s with edges between any A records sharing a `b_record_id` in `sample_key.csv` (`2,498` components). Outer folds partition components, ensuring **neither an A record nor a shared B partner ever crosses between outer-train and outer-validation**.
2. **Fold-local alias learning (`learn_maps_from_pos_df`)**: Inside each outer fold, data-driven token and city alias maps are learned **exclusively from `outer_train` positive pairs** (seeded only with static domain abbreviations).
3. **Inner 5-fold Stage 1 cross-fitting (`cross_fit_stage1_inner`)**: `outer_train` is split into 5 inner group folds. Each `outer_train` candidate receives `inner_oof_p1` from an inner `Stage 1` model trained on `4/5` of `outer_train` — **zero `outer_val` labels ever touch any Stage 1 model**.
4. **Consistent competition scoring**: `outer_val` candidates and unsampled rival A rows are scored using the ensemble of the 5 inner `Stage 1` models trained strictly on `outer_train`. `compute_competition_features` runs over this leak-free `p1_all` vector.
5. **Inner Stage 2 cross-fitting & threshold freeze**: `Stage 2` is inner-cross-fitted across the 5 inner folds of `outer_train` (`p1 >= 0.01`) to produce `inner_oof_p2`. Decision threshold $t_f \in [0.20, 0.90]$ is selected to maximize F1 on `outer_train` (counting `outer_train` blocker misses in the denominator) and **frozen** before scoring `outer_val`.
6. **End-to-end recall accounting**: On `outer_val`, `apply_decisions` (`threshold = t_f`, `cap_per_a = 5`) emits predicted pairs, and **every true `outer_val` pair missed by blocking is counted as a false negative**.
7. **Automated regression protection**: [`tests/test_leakage_and_determinism.py`](tests/test_leakage_and_determinism.py) (`test_cross_stage_leakage_guard`, `test_outer_fold_map_isolation`) constructs synthetic group-identity indicator features that immediately fail `pytest` if cross-stage or fold-map leakage is reintroduced.

### Remaining Transductive Note

In both validation and inference, corpus-wide unsupervised statistics — token document frequencies (`compute_token_idf`) and character 3-gram TF-IDF weights (`TfidfVectorizer`), as well as unlabeled rival pairs in `compute_competition_features` — are computed over the full input registers `register_a.csv` and `register_b.csv` **without using any labels**. This matches actual deployment (where both complete input CSVs are passed to `run.sh`), though performance on registers of substantially different size or density could shift slightly.

---

## 12. Performance and Results

All final validation figures below are **`VERIFIED`** from [`evaluation_report.md`](evaluation_report.md) and [`FINAL_AUDIT.md`](FINAL_AUDIT.md) on commit `bfe3b6215496af6e217b56dd74fdda296131984f` (`2,500` sampled A rows, `1,649` positive pairs, `920` zero-match A rows, `742,983` total candidates).

### Leakage-Safe 3-Seed Outer 5-Fold Nested CV (`VERIFIED`)

| Seed | Candidate Recall | Precision | End-to-End Recall | End-to-End F1 | Outer Fold F1 Range | TP | FP | Missed Positives (FN) | Zero-Match A Rows w/ $\ge 1$ FP |
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|
| `42` | `0.9309` (`1,535/1,649`) | `0.9903` | `0.9260` | `0.9571` | `[0.9401, 0.9652]` | `1,527` | `15` | `122` (`114` blocker + `8` model) | `6 / 920` (`0.65%`) |
| `123` | `0.9309` (`1,535/1,649`) | `0.9929` | `0.9266` | `0.9586` | `[0.9500, 0.9685]` | `1,528` | `11` | `121` (`114` blocker + `7` model) | `4 / 920` (`0.43%`) |
| `999` | `0.9309` (`1,535/1,649`) | `0.9871` | `0.9297` | `0.9575` | `[0.9516, 0.9667]` | `1,533` | `20` | `116` (`114` blocker + `2` model) | `7 / 920` (`0.76%`) |
| **3-Seed Mean** | **`0.9309`** | **`0.9901`** | **`0.9274`** | **`0.9577`** | **`[0.9571, 0.9586]`** | — | — | — | — |

Notice how close end-to-end recall (`0.9274`) is to the candidate-recall ceiling (`0.9309`): **within the retrieved candidate set, the two-stage model recovers ~99.6% of reachable true matches while maintaining `99.01%` precision.**

### Strictly Held-Out Robustness Checks (`VERIFIED` on Seed 42 Outer Folds)

Evaluated by applying each of Seed 42's 5 outer-fold bundles (maps, Stage 1, Stage 2, and frozen threshold $t_f$) strictly to degraded versions of the held-out `outer_val` records:

| Held-Out Condition | Candidate Recall | Precision | End-to-End Recall | End-to-End F1 | $\Delta$ F1 vs Seed 42 Clean (`0.9571`) |
|---|---:|---:|---:|---:|---:|
| Clean registers (Seed 42 baseline) | `0.9309` | `0.9903` | `0.9260` | `0.9571` | `0.0000` |
| **Raw `registry_ref` blanked in both A & B** | `0.9236` | `0.9902` | `0.9187` | **`0.9531`** | `-0.0039` |
| **15% random name typos + 20% dropped city/addr (both A & B)** | `0.8678` | `0.9902` | `0.8587` | **`0.9198`** | `-0.0373` |

*Distinction from historical in-sample stress tests*: Earlier pre-audit experiments ([`EXPERIMENTS.md`](EXPERIMENTS.md) Section 6) evaluated time-guard candidate caps (`cap = 15` $\rightarrow$ `0.9624`, `cap = 10` $\rightarrow$ `0.9568`, `cap = 10 + single_s1` $\rightarrow$ `0.9562`) using the final shipped models on `sample_key.csv`. Those figures are **in-sample** (`-0.0056` to `-0.0062` relative F1 cost when the guard fires) and must not be confused with the held-out nested-CV score (`0.9577`).

### Expected Unseen-Set Score Declaration ([`claims.json`](claims.json))

Performance on `sample_key.csv` is an estimate from `2,500` sampled A rows, not an observed hidden-set score. Grounded in the `0.9577` 3-seed nested-CV F1 minus a conservative `~0.017` allowance for potential unseen noise and missing `registry_ref` patterns, [`claims.json`](claims.json) declares **expected** unseen performance of `expected_precision = 0.975`, `expected_recall = 0.910`, and `expected_f1 = 0.941`.

---

## 13. Runtime and Offline Deployment

### Self-Contained Offline Execution ([`run.sh`](run.sh))

1. **Single-thread enforcement**: Exports `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, and `PYTHONDONTWRITEBYTECODE=1`.
2. **Interpreter discovery**: Checks `python3` and `python` first; if the default interpreter is unsupported (e.g., Python `3.13` or `3.14`), searches `PATH` in order for `python3.12`, `python3.11`, and `python3.10`. Fails cleanly with an explicit error if none of `3.10–3.12` is present.
3. **Pinned Linux `x86_64` wheels**: `wheels/py310`, `wheels/py311`, and `wheels/py312` vendor `manylinux2014_x86_64` binaries for the exact stack in [`requirements.txt`](requirements.txt) (`numpy==1.26.2`, `pandas==2.1.3`, `scipy==1.13.1`, `scikit-learn==1.5.1`, `rapidfuzz==3.13.0` + pure-Python transitive wheels), guaranteeing exact pickle compatibility for `stage1.pkl` and `stage2.pkl`.
4. **Zero-network local extraction**: If pinned packages are not already importable, `run.sh` unpacks `wheels/pyXYZ/*.whl` directly into `.deps/pyXYZ` using Python's built-in `zipfile` module (falling back to `pip install --no-index --target` and `venv` only if needed) and prepends `.deps/pyXYZ` to `PYTHONPATH` without touching system Python. Subsequent runs reuse `.deps/pyXYZ`.

### Adaptive Time Guard ([`src/pipeline.py`](src/pipeline.py))

`run.sh` exports `RUN_START_EPOCH` so `pipeline.py` tracks **total wall-clock elapsed time including dependency unpacking** against `TIME_BUDGET_SEC` (default `80.0 s`, leaving a `10 s` buffer below the `90 s` hard limit):

- **Checkpoint 1 (`> 35%` = `28.0 s` before blocking)**: Tightens blocking to `c3_topk = 5, cap_per_a = 10` (`blocking_tightened`).
- **Checkpoint 2 (`> 55%` = `44.0 s` before features)**: Truncates retrieved candidates to `max_per_a = 10` (`features_cap_10`).
- **Checkpoint 3 (`> 78%` = `62.4 s` before Stage 1)**: Runs `fold_models[0]` only (`stage1_single_model`).

### Verified and Reported Runtime Summary (Commit `bfe3b62`)

| Environment | Evidence Status | Python | Dependency Setup | Pipeline Time | Total `run.sh` Time | Time Guard | Output Pairs | `check_format.py` |
|---|---|---|---|---:|---:|---|---:|---|
| **macOS `arm64` (M3, 1 thread, Run 1)** | `VERIFIED` | `3.12.7` | Pre-installed | `25.42 s` | `27.42 s` (`935 MiB` RSS) | `none` (full `cap=15`) | **`30,139`** | `OK` |
| **macOS `arm64` (M3, 1 thread, Run 2)** | `VERIFIED` | `3.12.7` | Pre-installed | `25.24 s` | `27.71 s` | `none` (byte-identical) | **`30,139`** | `OK` |
| **Linux `x86_64` Codespace (1 core, clean)** | `REPORTED` (`bfe3b62`) | `3.12.3` | Offline wheel unpack (`wheels/py312`) | `42.14 s` | **`61.43 s`** | **`features_cap_10` fired** (`10/A`) | **`29,914`** | `OK` |

**Important distinction between the two outputs**:
- The committed [`problemA/matches.csv`](matches.csv) (`30,139` unique pairs, `check_format.py` OK) was generated by an unrestricted full-cap (`cap_per_a = 15`) run where `Time guard` was `none`.
- On the reported clean single-core Linux Codespace run of `bfe3b62`, one-time wheel unpacking plus deterministic `np.lexsort` blocking pushed cumulative elapsed time past `44.0 s` (`55%` of `80.0 s`) prior to feature extraction. The time guard worked as intended — tightening candidates from `15` to `10` per A record so the entire clean run finished safely in `61.43 s` (`< 90 s`), producing `29,914` valid pairs (`in-sample` F1 cost of `features_cap_10` is `-0.0056`).

---

## 14. How Our Previous Amazon MLL Challenge Experience Helped Us

Approaching Problem A felt structured and manageable largely because we had previously worked through an end-to-end competitive machine-learning problem in the **Amazon ML Challenge** context. Rather than jumping straight into model tuning or complex architectures, we brought over a disciplined engineering workflow that translated directly to entity resolution:

- **Constraint-first problem framing**: Before writing model code, we mapped out the hard operational envelope — single CPU core, 90-second cold-start wall clock, no network, headerless ID output, and evaluation on unseen registers — and treated latency and packaging as first-class design requirements rather than last-minute fixes.
- **EDA before modeling**: Just as profiling noisy catalog data is essential before choosing representations, our Phase 0 inspection ([`train/eda.py`](train/eda.py)) uncovered critical dataset properties upfront: `36.80%` unmatched A records, `1`-to-many matches (`up to 3`), `2` shared B records, `~10.4%` ambiguous `DD/MM` vs `MM/DD` dates, 3-letter city codes, and the leading-letter `registry_ref` suffix pattern. Every downstream normalization and decision rule came directly from those observations.
- **Decomposing retrieval, local scoring, and contextual ranking**: Public competitive ML patterns — multi-channel candidate retrieval, fast gradient-boosted pairwise scoring, neighborhood/competition features, and metric-aligned thresholding — inspired the high-level decomposition of our pipeline.
- **Error-driven iteration and honest validation**: Instead of chasing leaderboard-style training scores, we audited failure modes (such as cross-stage OOF leakage between Stage 1 and Stage 2, `city_prefix4` collisions, and non-deterministic tie-breaking), measured every runtime-vs-recall trade-off explicitly, and packaged reproducible offline artifacts.

At the same time, **nothing was copied or reused from an existing Amazon solution.** Entity resolution across corporate registries posed fundamentally different domain challenges — canonicalizing multi-jurisdiction legal suffixes (`GmbH`, `KK`, `Pvt Ltd`, `SARL`), handling dual-interpretation dates, designing asymmetric rare-token IDF penalties for parent-vs-subsidiary decoys, grouping validation folds by `(A, B)` connected components, and engineering a zero-network self-extracting wheel runner under a 90-second cap. All code in this repository was written from scratch for Solvendo Problem A.

---

## 15. Project Structure

```text
problemA/
├── run.sh                              # Self-contained single-core offline entry point
├── requirements.txt                    # Pinned runtime dependencies (numpy, pandas, scipy, sklearn, rapidfuzz)
├── claims.json                         # Expected unseen precision/recall/F1 + measurement methodology
├── matches.csv                         # Generated output on provided registers (30,139 unique pairs)
├── README.md                           # Comprehensive technical documentation (this file)
├── SETUP.md                            # Offline Linux x86_64 installation and execution guide
├── ARCHITECTURE.md                     # Initial architecture specification summary
├── AUDIT.md                            # Mid-project risk and Linux compatibility audit
├── FINAL_AUDIT.md                      # Final audit record, evidence labels, and reproduction commands
├── EXPERIMENTS.md                      # Historical iteration log and final post-audit benchmarks
├── LINUX_VERIFY.md                     # Commands used for external Linux Codespace verification
├── eda_report.md                       # Phase 0 exploratory data analysis findings
├── evaluation_report.md                # Verified 3-seed leakage-safe nested CV & held-out robustness report
├── artifacts/                          # Shipped serialized models and canonical maps
│   ├── stage1.pkl                      # 5-fold Stage 1 HistGradientBoostingClassifier ensemble
│   ├── stage2.pkl                      # 5-fold Stage 2 HistGradientBoostingClassifier ensemble
│   ├── threshold.json                  # Decision config (threshold=0.55, cap_per_a=5, ownership=false)
│   └── token_maps.json                 # Token abbreviation (30) and city alias (33) maps
├── wheels/                             # Vendored manylinux2014_x86_64 wheels for offline installation
│   ├── py310/                          # Python 3.10 wheels
│   ├── py311/                          # Python 3.11 wheels
│   └── py312/                          # Python 3.12 wheels
├── src/                                # Production inference package
│   ├── __init__.py
│   ├── io_utils.py                     # String-preserving CSV loader & headerless match writer
│   ├── normalize.py                    # Name, legal suffix, city, address, date, and ref normalizers
│   ├── blocking.py                     # 3-channel bidirectional candidate retrieval & deterministic cap
│   ├── features.py                     # 65 float32 pairwise similarity and metadata features
│   ├── stage1.py                       # Stage 1 scorer with model-0 prefiltering
│   ├── stage2.py                       # Bidirectional competition features & Stage 2 scorer
│   ├── decide.py                       # Thresholding, per-A cap, deterministic tie-break & sort
│   └── pipeline.py                     # Inference orchestration & adaptive wall-clock time guard
├── train/                              # Offline analysis, training, and leakage-safe validation scripts
│   ├── eda.py                          # Phase 0 dataset profiling
│   ├── learn_maps.py                   # Token & city alias discovery from sample_key.csv
│   ├── build_training.py               # Candidate & feature cache builder for training scripts
│   ├── train_stage1.py                 # Stage 1 5-fold training
│   ├── train_stage2.py                 # Stage 2 training on competition features
│   ├── tune_threshold.py               # F1 grid search for threshold.json
│   ├── evaluate.py                     # Earlier evaluation script (superseded by nested_eval.py)
│   ├── audit_experiments.py            # Phase 5/6 registry_ref audit & feature-group ablations
│   ├── check_map_leakage.py            # Fold-local map leakage check
│   └── nested_eval.py                  # Authoritative 3-seed leakage-safe outer 5-fold nested CV
└── tests/                              # Automated unit, edge-case, and leakage regression suite (21 tests)
    ├── test_normalize.py               # Normalization, date ambiguity, and leading-zero unit tests
    ├── test_end_to_end.py              # Domain traps (prefix decoys, jurisdiction/legal conflicts, BOM/CSV quirks)
    └── test_leakage_and_determinism.py # Cross-stage leakage guard, map isolation, determinism & time guard tests
```

---

## 16. Installation and Execution

### Supported Platform

- **Target grader environment**: Linux `x86_64` (`manylinux2014_x86_64`) with **Python 3.10, 3.11, or 3.12**. Python `3.13+` is not supported because `numpy==1.26.2` has no prebuilt wheel for 3.13+.
- See [`SETUP.md`](SETUP.md) for manual `virtualenv` instructions if needed.

### Zero-Setup Offline Execution (from Repository Root)

`run.sh` automatically selects a compatible Python binary, unpacks offline wheels into `problemA/.deps/pyXYZ` on first run if packages are missing, enforces single-threading, and writes `matches.csv`:

```bash
# Standard invocation
./problemA/run.sh solvendo-problem-a/register_a.csv solvendo-problem-a/register_b.csv problemA/matches.csv

# Pinned to 1 physical CPU core on Linux
taskset -c 0 ./problemA/run.sh register_a.csv register_b.csv matches.csv

# Validate output format with Solvendo's checker
python3 solvendo-problem-a/check_format.py problemA/matches.csv
```

**Positional arguments**:
1. `<register_a.csv>`: Path to Register A input CSV.
2. `<register_b.csv>`: Path to Register B input CSV.
3. `<matches.csv>`: Destination path for predicted `(a_record_id, b_record_id)` pairs.

### Running Tests and Reproducing Leakage-Safe Validation

```bash
# Run all 21 unit, determinism, and leakage-guard tests
cd problemA && PYTHONPATH=. pytest -v tests/

# Reproduce the 3-seed leakage-safe outer 5-fold nested CV & held-out robustness report
cd problemA && OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONPATH=. python3 train/nested_eval.py
```

---

## 17. Output Format

`matches.csv` strictly conforms to [`solvendo-problem-a/check_format.py`](../solvendo-problem-a/check_format.py):

- **Encoding & line endings**: UTF-8, `\n` line terminators.
- **No header row**: Every line is a predicted match pair `a_record_id,b_record_id`.
- **Identifier integrity**: Uses exact `record_id` strings from the input files (never row indices), deduplicated and sorted lexicographically by `(a_record_id, b_record_id)`.

Illustrative format snippet:

```csv
A000001,B044517
A000003,B020583
A000014,B019204
```

---

## 18. Limitations

1. **Candidate-generation recall ceiling (`0.9309`)**: `114 / 1,649` positive pairs in `sample_key.csv` are not retrieved by blocking — predominantly entities with completely renamed strings (`71` pairs with `token_set_ratio < 50`) or blank names (`9` pairs) lacking a shared `registry_ref`.
2. **Sampled ground truth & unseen distribution shift**: `sample_key.csv` covers `2,500` (`5%`) of Register A. Unseen evaluation files with heavier typographical corruption (`-0.0373` F1 under synthetic 15% double-sided typos), new jurisdictions/scripts, or higher match multiplicity could lower F1 relative to nested CV (`0.9577`).
3. **Transductive corpus statistics & competition graph**: Blocking TF-IDF/IDF weights and Stage 2 competition features are computed across the full unlabeled input registers (`50k × 50k`). Substantially smaller or denser unseen registers could shift rank/gap distributions slightly, and shipped `artifacts/stage2.pkl` experienced a minor train/serve gap on unsampled rivals (scored by 5-fold Stage 1 average rather than OOF).
4. **Runtime variability & clean-start time guard**: Replacing `np.argpartition` with full `np.lexsort` inside `_sparse_topk` guaranteed strict tie-break determinism but increased blocking cost, causing the `TIME_BUDGET_SEC=80.0` guard (`features_cap_10` at `44.0 s`) to fire on a cold-start single-core Linux Codespace run (`61.43 s` total, `29,914` pairs vs `30,139` unguarded).
5. **Heuristic alias maps & ambiguous dates**: Token/city alias maps rely on training-set co-occurrence and static seeds, and dual-candidate `DD/MM` vs `MM/DD` date matching (`~10.4%` of rows) occasionally grants `date_full_agree = 1` by coincidence when day and month are transposed.
6. **Platform scope**: Bundled wheels target Linux `x86_64` on Python `3.10–3.12` only.

---

## 19. Future Improvements

None of the items below are implemented in the current submission; they represent concrete next steps if constraints or scope were expanded:

- **O(m) deterministic top-k selection in `_sparse_topk`**: Using `np.argpartition` for elements strictly above the $k$-th similarity value and sorting *only* ties at the boundary value would preserve 100% determinism while recovering `~6–10 s` of blocking speed, avoiding `features_cap_10` time-guard activation on cold Linux runs.
- **Metadata-backed secondary blocking channel**: Adding a tightly fan-out-capped `(jurisdiction, normalized_city, full_incorporation_date)` or `(jurisdiction, addr_number, rare_street_token)` channel could recover a subset of the `71` renamed-entity misses without lexical name overlap.
- **Shipped Stage 2 training via nested cross-fitting**: Updating [`train/train_stage2.py`](train/train_stage2.py) to mirror [`train/nested_eval.py`](train/nested_eval.py)'s inner cross-fitting when producing `artifacts/stage2.pkl` (rather than reusing the single Stage 1 `fold_id` split for shipped fold models).
- **Phonetic & transliteration normalization**: Adding lightweight phonetic keys or Romanization rules to handle cross-script transliteration variants beyond Latin diacritics.
- **Probability calibration**: Evaluating isotonic or Platt calibration on Stage 2 outputs so threshold `t` generalizes more smoothly across shifts in register match prevalence.

---

## 20. Conclusion

Problem A demonstrates that high-precision, high-recall entity resolution under strict offline single-core constraints depends far more on **disciplined systems and validation engineering** than on model complexity. By pairing domain-aware normalization with three complementary retrieval channels, encoding domain traps (parent-subsidiary rare-token mismatches, cross-jurisdiction homonyms, house-number conflicts, and date ambiguity) into 65 fast pairwise features, modeling graph-level candidate competition in Stage 2, and auditing our pipeline with leakage-safe 3-seed nested cross-validation (`F1 = 0.9577`) and self-contained offline packaging, the system achieves strong, reproducible accuracy well within the 90-second single-core envelope.
