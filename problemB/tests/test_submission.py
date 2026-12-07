"""Tests for human review overrides, deterministic packaging, and final answers schema."""
import json
import subprocess
import sys
from pathlib import Path

from src.adjudicator import merge_with_hitl
from src.config import BASE_DIR


def test_hitl_override_precedence():
    dp = [
        {
            "claim_id": "c-01",
            "tier": "Tier 1/2",
            "canonical_url": "https://treaties.un.org/x",
            "prosecutor": {"prosecutor_verdict": "supported", "confidence": 0.98, "reasoning": "auto"},
            "defense": {"defense_verdict": "no_contradiction", "confidence": 0.97, "reasoning": "ok"},
        }
    ]
    hitl = {
        "c-01": {
            "claim_id": "c-01",
            "verdict": "supported",
            "confidence": 0.96,
            "rubric_tier": "Tier A",
            "primary_source": "https://treaties.un.org/x",
            "reasoning": "Human verified",
            "review_status": "human_locked",
        }
    }
    merged = merge_with_hitl(dp, hitl)
    assert merged[0]["review_status"] == "human_locked"
    assert merged[0]["reasoning"] == "Human verified"


def test_final_answers_pass_official_checker():
    proc = subprocess.run(
        [sys.executable, str(BASE_DIR / "scripts" / "check_format.py"), str(BASE_DIR / "answers.json"), str(BASE_DIR / "claims.json")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "30 answers" in proc.stdout

    answers = json.loads((BASE_DIR / "answers.json").read_text(encoding="utf-8"))
    assert len(answers) == 30
