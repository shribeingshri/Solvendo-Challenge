"""Central configuration, constants, allowlists, and confidence rubric for Problem B."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
CLAIMS_PATH = BASE_DIR / "claims.json"
ANSWERS_PATH = BASE_DIR / "answers.json"
CLAIMS_CHECK_PATH = BASE_DIR / "claims_check.json"
HITL_WORKBENCH_PATH = BASE_DIR / "hitl_workbench.html"

SOURCES_DIR = BASE_DIR / "sources"
RAW_SOURCES_DIR = SOURCES_DIR / "raw"
CLEAN_SOURCES_DIR = SOURCES_DIR / "clean"
MANIFEST_PATH = SOURCES_DIR / "manifest.json"

AUDIT_DIR = BASE_DIR / "audit"
TRACE_PATH = AUDIT_DIR / "trace.jsonl"
DUAL_PASS_PATH = AUDIT_DIR / "dual_pass.json"
HITL_REVIEW_PATH = AUDIT_DIR / "hitl_review.json"

EXPECTED_CLAIM_COUNT = 30
CUTOFF_DATE = "2026-12-04"

ALLOWED_VERDICTS = ("supported", "contradicted", "unverifiable")
CONFIDENCE_MIN = 0.34
CONFIDENCE_MAX = 1.00

ALLOWED_DOMAINS = (
    "treaties.un.org",
    "www.un.org",
    "un.org",
    "www.wto.org",
    "wto.org",
    "www.nato.int",
    "nato.int",
    "www.icc-cpi.int",
    "icc-cpi.int",
    "documents.un.org",
)

# 6-Tier Evidentiary Confidence Rubric
CONFIDENCE_RUBRIC = {
    "Tier A": {"verdict": "supported", "min": 0.96, "max": 0.99, "label": "Direct Primary Proof Confirmed"},
    "Tier B": {"verdict": "contradicted", "min": 0.95, "max": 0.99, "label": "Direct Primary Contradiction Confirmed"},
    "Tier C": {"verdict": "unverifiable", "min": 0.85, "max": 0.92, "label": "Verified Non-Existence / Closed Source"},
    "Tier D": {"verdict": "any", "min": 0.72, "max": 0.85, "label": "Primary Text Found, Interpretive Nuance"},
    "Tier E": {"verdict": "unverifiable", "min": 0.55, "max": 0.68, "label": "Partial / Inconclusive Public Registry Check"},
    "Tier F": {"verdict": "any", "min": 0.34, "max": 0.42, "label": "Unresolved Three-Way Ambiguity"},
}

TIER3_CLAIM_IDS = ("c-04", "c-07", "c-12", "c-18", "c-23", "c-27", "c-29")

CONTRADICTION_PAIRS = (
    ("c-02", "c-21", "WTO total member count (164) vs Comoros as 166th member"),
    ("c-03", "c-14", "Sweden NATO accession year (7 March 2024 vs 2023)"),
    ("c-07", "c-26", "TPNW party count (100th party Tonga vs 96 states parties)"),
)
