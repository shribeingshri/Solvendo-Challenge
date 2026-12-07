"""Adjudication policy and 6-tier confidence rubric mapper (Phase 8)."""
from typing import Any, Dict, List, Optional

from src.guardrails import clamp_confidence_to_rubric


def suggest_adjudication(dual_entry: Dict[str, Any]) -> Dict[str, Any]:
    """Derive a policy-based candidate adjudication from Prosecutor + Defense outputs."""
    cid = dual_entry["claim_id"]
    pros = dual_entry["prosecutor"]
    defn = dual_entry["defense"]
    tier = dual_entry["tier"]

    if pros["prosecutor_verdict"] == "supported" and defn["defense_verdict"] == "no_contradiction":
        verdict = "supported"
        rubric_tier = "Tier A" if pros["confidence"] >= 0.95 else "Tier D"
        conf = clamp_confidence_to_rubric(pros["confidence"], rubric_tier, verdict)
        primary_source = dual_entry["canonical_url"]
        reasoning = pros["reasoning"]
    elif defn["defense_verdict"] == "contradicted":
        verdict = "contradicted"
        rubric_tier = "Tier B"
        conf = clamp_confidence_to_rubric(defn["confidence"], rubric_tier, verdict)
        primary_source = dual_entry["canonical_url"]
        reasoning = defn["reasoning"]
    else:
        verdict = "unverifiable"
        if tier == 3 or defn.get("discrepancy_type") == "no_public_primary_record":
            rubric_tier = "Tier C"
        else:
            rubric_tier = "Tier E"
        conf = clamp_confidence_to_rubric(defn["confidence"], rubric_tier, verdict)
        primary_source = ""
        reasoning = defn["reasoning"]

    return {
        "claim_id": cid,
        "verdict": verdict,
        "confidence": conf,
        "rubric_tier": rubric_tier,
        "primary_source": primary_source,
        "reasoning": reasoning,
        "review_status": "suggested_from_dual_pass",
        "source_tier": tier,
    }


def merge_with_hitl(
    dual_pass: List[Dict[str, Any]],
    hitl_reviews: Optional[Dict[str, Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Merge human-locked HITL decisions (if present) over dual-pass suggestions."""
    hitl_reviews = hitl_reviews or {}
    merged = []
    for entry in dual_pass:
        cid = entry["claim_id"]
        if cid in hitl_reviews and hitl_reviews[cid].get("review_status") == "human_locked":
            hr = hitl_reviews[cid]
            verdict = hr["verdict"]
            rubric_tier = hr.get("rubric_tier", "Tier A")
            conf = clamp_confidence_to_rubric(hr["confidence"], rubric_tier, verdict)
            merged.append(
                {
                    "claim_id": cid,
                    "verdict": verdict,
                    "confidence": conf,
                    "rubric_tier": rubric_tier,
                    "primary_source": hr.get("primary_source", "") if verdict != "unverifiable" else "",
                    "reasoning": hr["reasoning"],
                    "review_status": "human_locked",
                    "source_tier": entry["tier"],
                }
            )
        else:
            merged.append(suggest_adjudication(entry))
    return merged
