# Problem B: The Verifier — Adversarial Primary-Source Claim Verification

An artifact-gated, auditable fact-verification pipeline for **Solvendo Internship 2026 (Problem B)**. Given 30 geopolitical and treaty-status claims in [`claims.json`](claims.json) with uniform temporal cutoff `as_of: 2026-12-04`, the system routes each claim to canonical institutional registries, caches and hashes primary-source documents, runs an adversarial **Prosecutor vs. Defense** dual-pass audit with deterministic substring guardrails, computes 3-class Brier calibration diagnostics, compiles a zero-backend judge/HITL dashboard ([`hitl_workbench.html`](hitl_workbench.html)), and packages [`answers.json`](answers.json) and [`claims_check.json`](claims_check.json).

---

## 1. System Architecture

```mermaid
flowchart TD
    C0["claims.json (30 immutable claims, as_of: 2026-12-04)"] --> V0["claim_loader.py: Schema, unique ID, & cutoff validation"]
    V0 --> R0["source_router.py: Deterministic claim-to-source matrix"]
    R0 --> F0["01_fetch_sources.py: Domain allowlist, HTTP 200, anti-bot check, SHA-256 -> sources/raw/ & manifest.json"]
    F0 --> P0["source_parser.py: <= 2026-12-04 cutoff filter & structured extraction -> sources/clean/"]
    P0 --> DP["02_run_dual_pass.py --offline: Stateless Prosecutor + Defense"]
    DP --> PA["prosecutor.py: Verbatim confirmation extraction"]
    DP --> PB["defense.py: 5-point benchmark trap falsification"]
    PA --> G1["guardrails.py: Normalized substring match & manifest URL check"]
    PB --> G1
    G1 --> LOG["evidence_store.py -> audit/trace.jsonl & audit/dual_pass.json"]
    LOG --> HITL["hitl_workbench.html & audit/hitl_review.json"]
    HITL --> BLD["03_build_submission.py: Cross-claim contradiction & rubric clamping"]
    BLD --> CAL["calibration.py: 3-class Brier & sensitivity diagnostics -> claims_check.json"]
    BLD --> OUT["answers.json -> scripts/check_format.py"]
```

---

## 2. Source Acquisition, Provenance & Historical Cutoff

- **Domain Allowlist ([`src/config.py`](src/config.py))**: Automated fetching is restricted strictly to canonical institutional domains (`treaties.un.org`, `un.org`, `www.wto.org`, `www.nato.int`, `www.icc-cpi.int`, `documents.un.org`). Non-canonical press releases and blogs are blocked.
- **Provenance Ledger ([`sources/manifest.json`](sources/manifest.json))**: [`scripts/01_fetch_sources.py`](scripts/01_fetch_sources.py) caches all 13 primary HTML/JS/PDF documents (`HTTP 200`), verifies non-error/non-antibot responses, computes SHA-256 digests, and records ISO 8601 retrieval timestamps.
- **Temporal Cutoff (`<= 2026-12-04`)**: [`src/source_parser.py`](src/source_parser.py) parses action dates in UNTC, NATO, and WTO tables and excludes post-cutoff events (e.g., `7` post-cutoff rows excluded in `rome_statute_parties.json`) before downstream verification.

---

## 3. Claim Routing & Adversarial Dual-Pass Methodology

- **Claim Routing ([`src/source_router.py`](src/source_router.py))**: Maps 25 claims to cached institutional primary sources (UNTC depositary pages for BBNJ, Rome Statute, ATT, TPNW, Paris Agreement; UN GA Fifth Committee; NATO member directory; WTO member count/accession pages; Rome Statute Art. 126 PDF; BBNJ Art. 68 PDF) and 5 claims (`c-04, c-12, c-23, c-27, c-29`) to Tier 3 closed/non-canonical handling. Note that `c-07` (citing an ICAN press release) is routed directly to the authoritative UNTC TPNW depositary, which refutes it, and `c-18` is routed to `un_fifth_committee`, which lacks section-level Treaty Section staffing tables (`unverifiable`, `Tier E`).
- **Generalizable Prosecutor & Defense ([`src/evidence_extractor.py`](src/evidence_extractor.py), [`src/prosecutor.py`](src/prosecutor.py), [`src/defense.py`](src/defense.py))**: Both passes operate strictly on claim text, cutoff date, source metadata, and parsed `clean_doc` content — with zero `claim_id`-specific conditionals.
- **Optional Gemini Integration ([`src/llm_client.py`](src/llm_client.py))**: Supports `GEMINI_API_KEY` from environment variables with separate Prosecutor/Defense calls, strict JSON schema validation, and verbatim-quote + URL guardrails. When `GEMINI_API_KEY` is unset (or `--offline` is passed), execution automatically uses `deterministic_offline` (`deterministic-offline-v2`) without fabricating LLM calls. See [`SETUP.md`](SETUP.md) for reproduction instructions.

---

## 4. Deterministic Guardrails, HITL Workbench & Trace Logging

- **Guardrails ([`src/guardrails.py`](src/guardrails.py))**: Enforces manifest SHA-256 integrity, exact normalized-whitespace substring verification for every quote (`quote_failures = 0`), cross-claim contradiction blocking (`c-02` vs `c-21`, `c-03` vs `c-14`, `c-07` vs `c-26`), empty `primary_source` for `unverifiable` claims, and 6-tier confidence clamping (`0.34–1.00`, `unverifiable` capped at `0.92`).
- **HITL Workbench ([`hitl_workbench.html`](hitl_workbench.html))**: Zero-backend standalone HTML/JS dashboard displaying all 30 claims, cached source SHA-256 metadata, side-by-side Prosecutor/Defense quotes with character offsets, per-claim trace events, filters, and `Export hitl_review.json`.
- **Audit Trace ([`audit/trace.jsonl`](audit/trace.jsonl))**: Append-only JSONL log recording source fetches, parses, dual-pass requests, quote guardrail results, and submission packaging.

---

## 5. Confidence Rubric & Brier Diagnostics

Confidence is mapped to the 6-tier evidentiary rubric (`Tier A` `0.96–0.99`, `Tier B` `0.95–0.99`, `Tier C` `0.85–0.92`, `Tier D` `0.72–0.85`, `Tier E` `0.55–0.68`, `Tier F` `0.34–0.42`). [`src/calibration.py`](src/calibration.py) computes analytical 3-class Brier estimates in [`claims_check.json`](claims_check.json):

- `supported`: `12` claims (`mean_confidence = 0.96`)
- `contradicted`: `12` claims (`mean_confidence = 0.9758`)
- `unverifiable`: `6` claims (`mean_confidence = 0.8117`)
- **Estimated `expected_correct`**: `28.51 / 30` (analytical estimate, not observed accuracy)
- **Estimated `expected_brier`**: `0.087958` (vs `0.659` uniform `0.34` guessing baseline)

---

## 6. Installation, Execution & Testing

```bash
pip install -r problemB/requirements.txt

# 1. Fetch and parse canonical primary sources
python3 problemB/scripts/01_fetch_sources.py

# 2. Run offline dual-pass verification & quote guardrails
python3 problemB/scripts/02_run_dual_pass.py --offline

# 3. Build answers.json, claims_check.json, and hitl_workbench.html
python3 problemB/scripts/03_build_submission.py

# 4. Validate output schema with official format checker
python3 problemB/scripts/check_format.py problemB/answers.json problemB/claims.json

# 5. Run automated unit & integration tests (15 passed)
cd problemB && PYTHONPATH=. python3 -m pytest -q
```

---

## 7. Boundary Between Automated Suggestions and Human Review & Limitations

- **Human Review Boundary**: `audit/hitl_review.json` currently records `0 / 30` `human_locked` overrides; `answers.json` uses the deterministic primary-source extractions (`suggested_from_dual_pass`), which are transparently distinguishable in `hitl_workbench.html` and `claims_check.json`.
- **Limitations**: Tier 3 closed-source claims (`c-04, c-12, c-18, c-23, c-27, c-29`) cannot be resolved from public registries and are conservatively marked `unverifiable` with `primary_source: ""`. Live LLM dual-pass execution was not run because `GEMINI_API_KEY` is unset; all verdicts are grounded in deterministic primary-source extraction.
