"""Immutable claim loader and input schema validator (Phase 2)."""
import json
import re
from pathlib import Path
from typing import Any, Dict, List

from src.config import CLAIMS_PATH, CUTOFF_DATE, EXPECTED_CLAIM_COUNT

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REQUIRED_CLAIM_FIELDS = ("claim_id", "claim", "stated_source", "as_of")


class ClaimValidationError(ValueError):
    """Raised when claims.json fails input schema or integrity validation."""


def load_and_validate_claims(
    path: Path = CLAIMS_PATH,
    expected_count: int = EXPECTED_CLAIM_COUNT,
    expected_cutoff: str = CUTOFF_DATE,
) -> List[Dict[str, Any]]:
    """Load claims.json and validate schema, uniqueness, non-empty text, and cutoff."""
    if not path.exists():
        raise ClaimValidationError(f"Claims file not found: {path}")

    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, list):
        raise ClaimValidationError("claims.json must be a JSON array")

    if len(data) != expected_count:
        raise ClaimValidationError(
            f"Expected {expected_count} claims, found {len(data)}"
        )

    seen_ids = set()
    for idx, item in enumerate(data):
        if not isinstance(item, dict):
            raise ClaimValidationError(f"Entry {idx} is not a JSON object")
        for field in REQUIRED_CLAIM_FIELDS:
            if field not in item:
                raise ClaimValidationError(f"Entry {idx} missing required field {field!r}")
            val = item[field]
            if not isinstance(val, str) or not val.strip():
                raise ClaimValidationError(f"Entry {idx} has empty/non-string field {field!r}")

        cid = item["claim_id"].strip()
        if cid in seen_ids:
            raise ClaimValidationError(f"Duplicate claim_id: {cid!r}")
        seen_ids.add(cid)

        as_of = item["as_of"].strip()
        if not DATE_RE.match(as_of):
            raise ClaimValidationError(f"{cid}: invalid as_of date format {as_of!r}")
        if expected_cutoff and as_of != expected_cutoff:
            raise ClaimValidationError(
                f"{cid}: expected as_of={expected_cutoff!r}, got {as_of!r}"
            )

    return data
