"""Tests for Prosecutor and Defense schemas, generalization, and Gemini guardrails."""

import json
from types import SimpleNamespace

from src.defense import run_defense
from src.llm_client import GeminiClient
from src.prosecutor import run_prosecutor
from src.source_router import CLAIM_ROUTES, ClaimRoute


def _synthetic_route(source_id: str = "synth_untc", tier: int = 1) -> ClaimRoute:
    return ClaimRoute(
        claim_id="synthetic",
        tier=tier,
        institution="UNTC",
        source_id=source_id,
        canonical_url="https://treaties.un.org/Pages/ViewDetails.aspx?src=TREATY",
        document_or_table="Synthetic UNTC Status Table",
        verification_target="treaty status",
        known_risk="synthetic test",
    )


def test_tier3_closed_claim_handling():
    claim = {
        "claim_id": "c-04",
        "claim": "Internal memo",
        "stated_source": "Press",
        "as_of": "2026-12-04",
    }
    route = CLAIM_ROUTES["c-04"]
    p = run_prosecutor(claim, route, None)
    d = run_defense(claim, route, None)
    assert p["prosecutor_verdict"] == "insufficient"
    assert d["defense_verdict"] == "unverifiable"
    assert p["execution_mode"] == "deterministic_offline"


def test_dual_pass_contradiction_on_fixture():
    claim = {
        "claim_id": "c-16",
        "claim": "Tonga signed and ratified",
        "stated_source": "UNTC",
        "as_of": "2026-12-04",
    }
    route = CLAIM_ROUTES["c-16"]
    clean_doc = {
        "participants": [
            {
                "participant": "Tonga",
                "signature_raw": "",
                "action_raw": "7 Jul 2026 a",
                "action_iso": "2026-07-07",
                "raw_row": "Tonga |  | 7 Jul 2026 a",
            }
        ],
        "text_lines": ["Tonga", "7 Jul 2026 a"],
        "raw_text": "Tonga |  | 7 Jul 2026 a",
    }
    p = run_prosecutor(claim, route, clean_doc)
    d = run_defense(claim, route, clean_doc)
    assert p["prosecutor_verdict"] == "insufficient"
    assert d["defense_verdict"] == "contradicted"
    assert d["discrepancy_type"] == "legal_action_mismatch"


def test_generalization_unseen_claim_ids_signatories_swap():
    claim = {
        "claim_id": "synth-99",
        "claim": "The Synthetic Convention currently has 88 states parties.",
        "stated_source": "UNTC",
        "as_of": "2026-12-04",
    }
    route = _synthetic_route()
    clean_doc = {
        "participants": [],
        "text_lines": ["Signatories : | 88. Parties : | 41"],
        "raw_text": "Signatories : | 88. Parties : | 41",
    }
    p = run_prosecutor(claim, route, clean_doc)
    d = run_defense(claim, route, clean_doc)
    assert p["prosecutor_verdict"] == "insufficient"
    assert d["defense_verdict"] == "contradicted"
    assert d["discrepancy_type"] == "signatories_vs_parties_swap"


def test_generalization_unseen_claim_id_post_cutoff_and_day_count():
    # Post-cutoff participant action
    claim_cutoff = {
        "claim_id": "x-42",
        "claim": "Atlantis ratified the treaty.",
        "stated_source": "UNTC",
        "as_of": "2026-12-04",
    }
    clean_cutoff = {
        "participants": [
            {
                "participant": "Atlantis",
                "signature_raw": "10 Jan 2025",
                "action_raw": "15 Dec 2026",
                "action_iso": "2026-12-15",
                "raw_row": "Atlantis | 10 Jan 2025 | 15 Dec 2026",
            }
        ],
        "text_lines": ["Atlantis | 10 Jan 2025 | 15 Dec 2026"],
        "raw_text": "Atlantis | 10 Jan 2025 | 15 Dec 2026",
    }
    route = _synthetic_route()
    assert run_prosecutor(claim_cutoff, route, clean_cutoff)["prosecutor_verdict"] == "insufficient"
    d_cut = run_defense(claim_cutoff, route, clean_cutoff)
    assert d_cut["defense_verdict"] == "contradicted"
    assert d_cut["discrepancy_type"] == "post_cutoff_event"

    # Operative clause day-count mismatch
    claim_days = {
        "claim_id": "z-101",
        "claim": "Article 12 provides that the treaty enters into force 30 days after deposit.",
        "stated_source": "Treaty Text",
        "as_of": "2026-12-04",
    }
    clean_days = {
        "text_lines": ["Article 12: This treaty shall enter into force 90 days after deposit."],
        "raw_text": "Article 12: This treaty shall enter into force 90 days after deposit.",
    }
    d_days = run_defense(claim_days, route, clean_days)
    assert d_days["defense_verdict"] == "contradicted"
    assert d_days["discrepancy_type"] == "day_count_mismatch"


class _MockSession:
    def __init__(self, payload: dict, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def post(self, url, params=None, json=None, timeout=30):  # noqa: A002
        outer = {
            "candidates": [
                {"content": {"parts": [{"text": self._payload}]}}
            ]
        }
        return SimpleNamespace(
            status_code=self.status_code,
            text=str(outer),
            json=lambda: outer,
        )


def test_gemini_client_valid_and_hallucinated_quote_fallback():
    claim = {
        "claim_id": "synth-llm-1",
        "claim": "The Synthetic Convention currently has 41 states parties.",
        "stated_source": "UNTC",
        "as_of": "2026-12-04",
    }
    route = _synthetic_route()
    clean_doc = {
        "participants": [],
        "text_lines": ["Signatories : | 88. Parties : | 41"],
        "raw_text": "Signatories : | 88. Parties : | 41",
    }

    # 1. Valid Gemini JSON with verbatim quote
    valid_json = json.dumps(
        {
            "prosecutor_verdict": "supported",
            "supporting_quote": "Signatories : | 88. Parties : | 41",
            "evidence_location": "Synthetic UNTC Status Table",
            "reasoning": "Header confirms 41 parties.",
            "confidence": 0.96,
            "limitations": "",
        }
    )
    client_ok = GeminiClient(api_key="test-key", session=_MockSession(valid_json))
    res_ok = run_prosecutor(claim, route, clean_doc, llm_client=client_ok)
    assert res_ok["execution_mode"] == "gemini_api"
    assert res_ok["model"] == "gemini-2.5-pro"
    assert res_ok["prosecutor_verdict"] == "supported"

    # 2. Hallucinated quote rejected -> deterministic_offline_fallback
    bad_json = json.dumps(
        {
            "prosecutor_verdict": "supported",
            "supporting_quote": "Fabricated quote not in document",
            "evidence_location": "Synthetic UNTC Status Table",
            "reasoning": "Invented.",
            "confidence": 0.99,
            "limitations": "",
        }
    )
    client_bad = GeminiClient(api_key="test-key", session=_MockSession(bad_json))
    res_fb = run_prosecutor(claim, route, clean_doc, llm_client=client_bad)
    assert res_fb["execution_mode"] == "deterministic_offline_fallback"
    assert res_fb["model"] == "deterministic-offline-v2"
    assert res_fb["supporting_quote"] == "Signatories : | 88. Parties : | 41"
