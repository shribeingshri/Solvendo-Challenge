"""Tests for claim input loading and schema validation."""
import json
from pathlib import Path
import pytest

from src.claim_loader import ClaimValidationError, load_and_validate_claims


def test_real_claims_valid():
    claims = load_and_validate_claims()
    assert len(claims) == 30
    assert len({c["claim_id"] for c in claims}) == 30


def test_duplicate_claim_id_fails(tmp_path: Path):
    bad = [
        {"claim_id": "c-01", "claim": "A", "stated_source": "UN", "as_of": "2026-12-04"},
        {"claim_id": "c-01", "claim": "B", "stated_source": "UN", "as_of": "2026-12-04"},
    ]
    p = tmp_path / "claims.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ClaimValidationError, match="Duplicate"):
        load_and_validate_claims(p, expected_count=2)


def test_missing_field_or_bad_date_fails(tmp_path: Path):
    bad = [{"claim_id": "c-01", "claim": "", "stated_source": "UN", "as_of": "2026-12-04"}]
    p = tmp_path / "claims.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ClaimValidationError):
        load_and_validate_claims(p, expected_count=1)

    bad2 = [{"claim_id": "c-01", "claim": "Text", "stated_source": "UN", "as_of": "2026/12/04"}]
    p.write_text(json.dumps(bad2), encoding="utf-8")
    with pytest.raises(ClaimValidationError, match="invalid as_of"):
        load_and_validate_claims(p, expected_count=1)
