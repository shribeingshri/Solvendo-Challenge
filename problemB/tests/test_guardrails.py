"""Tests for quote guardrails, manifest checks, contradictions, and output guardrails."""
from src.guardrails import (
    check_cross_claim_contradictions,
    clamp_confidence_to_rubric,
    validate_final_answers,
    validate_source_url_in_manifest,
    verify_quote_substring,
)


def test_quote_substring_validation():
    raw = "Entry into force : 17 January 2026,\n  in accordance with article 68(1)."
    ok, pos = verify_quote_substring("17 January 2026, in accordance with article 68(1)", raw)
    assert ok is True and pos >= 0
    bad, _ = verify_quote_substring("17 January 2025", raw)
    assert bad is False


def test_manifest_url_and_contradiction_guardrails():
    manifest = {"s1": {"url": "https://treaties.un.org/x", "validation_status": "valid"}}
    assert validate_source_url_in_manifest("https://treaties.un.org/x", manifest) is True
    assert validate_source_url_in_manifest("https://fake.org/x", manifest) is False

    by_id = {"c-02": {"verdict": "supported"}, "c-21": {"verdict": "supported"}}
    conflicts = check_cross_claim_contradictions(by_id)
    assert len(conflicts) == 1


def test_confidence_clamping_and_unverifiable_source():
    assert clamp_confidence_to_rubric(0.99, "Tier C", "unverifiable") == 0.92
    assert clamp_confidence_to_rubric(0.10, "Tier F", "unverifiable") == 0.34

    claims = [{"claim_id": f"c-{i:02d}"} for i in range(1, 31)]
    manifest = {"s1": {"url": "https://treaties.un.org/x", "validation_status": "valid"}}
    answers = [
        {"claim_id": f"c-{i:02d}", "verdict": "unverifiable", "confidence": 0.85, "primary_source": "https://treaties.un.org/x" if i == 1 else "", "reasoning": "ok"}
        for i in range(1, 31)
    ]
    errs = validate_final_answers(answers, claims, manifest)
    assert any("must have empty primary_source" in e for e in errs)
