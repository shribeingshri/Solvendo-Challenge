"""Deterministic input, evidence, cross-claim, and output guardrails (Phase 5)."""
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from src.config import (
    ALLOWED_DOMAINS,
    ALLOWED_VERDICTS,
    BASE_DIR,
    CONFIDENCE_MAX,
    CONFIDENCE_MIN,
    CONFIDENCE_RUBRIC,
    CONTRADICTION_PAIRS,
    EXPECTED_CLAIM_COUNT,
)
from src.evidence_store import sha256_file
from src.source_fetcher import validate_domain_allowlist


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def verify_quote_substring(quote: str, raw_text: str) -> Tuple[bool, int]:
    """Verify that quote exists as a normalized substring in cached raw_text."""
    if not quote or not quote.strip() or not raw_text:
        return False, -1
    nq = _norm_ws(quote)
    nt = _norm_ws(raw_text)
    idx = nt.find(nq)
    return (idx >= 0), idx


def validate_manifest_guardrail(
    manifest: Dict[str, Any], base_dir: Path = BASE_DIR
) -> List[str]:
    """Validate domain allowlist, HTTP 200, and SHA-256 integrity of cached raw artifacts."""
    errors: List[str] = []
    for sid, entry in manifest.items():
        url = entry.get("url", "")
        try:
            validate_domain_allowlist(url, ALLOWED_DOMAINS)
        except Exception as exc:
            errors.append(f"{sid}: {exc}")
            continue
        if entry.get("http_status") != 200:
            errors.append(f"{sid}: http_status is {entry.get('http_status')!r}, expected 200")
        raw_rel = entry.get("local_path")
        clean_rel = entry.get("clean_path")
        if not raw_rel or not (base_dir / raw_rel).exists():
            errors.append(f"{sid}: missing raw artifact {raw_rel}")
        elif sha256_file(base_dir / raw_rel) != entry.get("sha256"):
            errors.append(f"{sid}: SHA-256 mismatch on {raw_rel}")
        if not clean_rel or not (base_dir / clean_rel).exists():
            errors.append(f"{sid}: missing clean artifact {clean_rel}")
    return errors


def validate_source_url_in_manifest(url: str, manifest: Dict[str, Any]) -> bool:
    if not url:
        return False
    return any(entry.get("url") == url and entry.get("validation_status") == "valid" for entry in manifest.values())


def check_cross_claim_contradictions(
    answers_by_id: Dict[str, Dict[str, Any]]
) -> List[Dict[str, str]]:
    """Detect mutually exclusive claim pairs both marked 'supported'."""
    conflicts: List[Dict[str, str]] = []
    for c1, c2, desc in CONTRADICTION_PAIRS:
        v1 = answers_by_id.get(c1, {}).get("verdict")
        v2 = answers_by_id.get(c2, {}).get("verdict")
        if v1 == "supported" and v2 == "supported":
            conflicts.append({"claim_a": c1, "claim_b": c2, "reason": desc})
    return conflicts


def clamp_confidence_to_rubric(confidence: float, rubric_tier: str, verdict: str) -> float:
    """Clamp confidence within the 6-Tier Evidentiary Confidence Rubric and global bounds."""
    c = max(CONFIDENCE_MIN, min(CONFIDENCE_MAX, float(confidence)))
    if rubric_tier in CONFIDENCE_RUBRIC:
        band = CONFIDENCE_RUBRIC[rubric_tier]
        c = max(band["min"], min(band["max"], c))
    if verdict == "unverifiable":
        c = min(c, 0.92)
    return round(c, 2)


def validate_final_answers(
    answers: List[Dict[str, Any]],
    claims: List[Dict[str, Any]],
    manifest: Dict[str, Any],
) -> List[str]:
    """Run all output guardrails matching check_format.py plus provenance & contradiction checks."""
    errors: List[str] = []
    if len(answers) != EXPECTED_CLAIM_COUNT:
        errors.append(f"Expected {EXPECTED_CLAIM_COUNT} answers, got {len(answers)}")

    want_ids = [c["claim_id"] for c in claims]
    got_ids = [a.get("claim_id") for a in answers]
    if set(want_ids) != set(got_ids) or len(got_ids) != len(set(got_ids)):
        errors.append("Claim IDs in answers do not match unique claim IDs in claims.json")

    by_id: Dict[str, Dict[str, Any]] = {}
    for a in answers:
        cid = a.get("claim_id", "?")
        by_id[cid] = a
        v = a.get("verdict")
        c = a.get("confidence")
        src = a.get("primary_source", "")
        rsn = a.get("reasoning", "")

        if v not in ALLOWED_VERDICTS:
            errors.append(f"{cid}: invalid verdict {v!r}")
        if not isinstance(c, (int, float)) or isinstance(c, bool) or not (CONFIDENCE_MIN <= c <= CONFIDENCE_MAX):
            errors.append(f"{cid}: invalid confidence {c!r}")
        if not isinstance(rsn, str) or not rsn.strip():
            errors.append(f"{cid}: empty reasoning")
        if v in ("supported", "contradicted"):
            if not isinstance(src, str) or not src.strip():
                errors.append(f"{cid}: verdict {v} requires non-empty primary_source")
            elif not validate_source_url_in_manifest(src, manifest):
                errors.append(f"{cid}: primary_source {src!r} not in verified manifest")
        elif v == "unverifiable":
            if src != "":
                errors.append(f"{cid}: unverifiable claim must have empty primary_source, got {src!r}")

    conflicts = check_cross_claim_contradictions(by_id)
    for conf in conflicts:
        errors.append(
            f"Cross-claim contradiction: {conf['claim_a']} and {conf['claim_b']} both supported ({conf['reason']})"
        )
    return errors
