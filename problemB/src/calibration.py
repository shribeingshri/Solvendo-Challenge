"""Brier score and calibration diagnostics (Phase 9).

All expected values are analytical estimates under the stated confidence
probabilities, NOT observed grading accuracy.
"""
from typing import Any, Dict, List


def brier_if_correct(c: float) -> float:
    """3-class Brier score when assigned verdict is correct: (c - 1)^2 + 2*((1 - c)/2)^2."""
    return (c - 1.0) ** 2 + 2.0 * (((1.0 - c) / 2.0) ** 2)


def brier_if_wrong(c: float) -> float:
    """3-class Brier score when assigned verdict is wrong: c^2 + (1 - (1 - c)/2)^2 + ((1 - c)/2)^2."""
    other = (1.0 - c) / 2.0
    return (c ** 2) + ((1.0 - other) ** 2) + (other ** 2)


def expected_brier_item(c: float) -> float:
    """Expected 3-class Brier score for a single claim with confidence c."""
    return c * brier_if_correct(c) + (1.0 - c) * brier_if_wrong(c)


def compute_calibration_diagnostics(answers: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute expected_correct, expected_brier, baselines, sensitivity, and breakdown."""
    n = len(answers)
    if n == 0:
        raise ValueError("Cannot compute calibration diagnostics on empty answers list")

    per_claim = []
    by_verdict: Dict[str, List[float]] = {"supported": [], "contradicted": [], "unverifiable": []}

    for a in answers:
        c = float(a["confidence"])
        v = a["verdict"]
        exp_b = expected_brier_item(c)
        per_claim.append(
            {
                "claim_id": a["claim_id"],
                "verdict": v,
                "confidence": round(c, 4),
                "brier_if_correct": round(brier_if_correct(c), 6),
                "brier_if_wrong": round(brier_if_wrong(c), 6),
                "expected_brier": round(exp_b, 6),
            }
        )
        by_verdict.setdefault(v, []).append(c)

    expected_correct = sum(float(a["confidence"]) for a in answers)
    expected_brier = sum(p["expected_brier"] for p in per_claim) / n

    # Sensitivity: flip 2 or 3 lowest-confidence claims to wrong, rest correct
    sorted_asc = sorted(answers, key=lambda x: float(x["confidence"]))
    def _stress_brier(k_wrong: int) -> float:
        total = 0.0
        for idx, item in enumerate(sorted_asc):
            c = float(item["confidence"])
            total += brier_if_wrong(c) if idx < k_wrong else brier_if_correct(c)
        return round(total / n, 6)

    # Baselines
    uniform_034 = round(expected_brier_item(0.34), 6)
    flat_070 = round(0.70 * brier_if_correct(0.70) + 0.30 * brier_if_wrong(0.70), 6)

    verdict_breakdown = {}
    for v, cs in by_verdict.items():
        if cs:
            verdict_breakdown[v] = {
                "count": len(cs),
                "mean_confidence": round(sum(cs) / len(cs), 4),
                "mean_expected_brier": round(sum(expected_brier_item(c) for c in cs) / len(cs), 6),
            }
        else:
            verdict_breakdown[v] = {"count": 0, "mean_confidence": 0.0, "mean_expected_brier": 0.0}

    return {
        "note": "All expected_correct and expected_brier figures are analytical estimates, not observed accuracy.",
        "n_claims": n,
        "expected_correct_estimate": round(expected_correct, 4),
        "expected_brier_estimate": round(expected_brier, 6),
        "baselines": {
            "uniform_guessing_034": uniform_034,
            "flat_070_at_70pct_acc": flat_070,
        },
        "sensitivity_stress_test": {
            "all_correct_brier": _stress_brier(0),
            "2_lowest_conf_wrong_brier": _stress_brier(2),
            "3_lowest_conf_wrong_brier": _stress_brier(3),
        },
        "verdict_breakdown": verdict_breakdown,
        "per_claim": per_claim,
    }
