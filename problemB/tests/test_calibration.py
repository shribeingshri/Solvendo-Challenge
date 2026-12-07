"""Tests for 3-class Brier score calculation and sensitivity diagnostics."""
import pytest

from src.calibration import (
    brier_if_correct,
    brier_if_wrong,
    compute_calibration_diagnostics,
    expected_brier_item,
)


def test_manual_brier_values():
    # For c = 0.80:
    # if correct: (0.8 - 1)^2 + 2*(0.1)^2 = 0.04 + 0.02 = 0.06
    # if wrong:   0.8^2 + (1 - 0.1)^2 + 0.1^2 = 0.64 + 0.81 + 0.01 = 1.46
    # expected:   0.8*0.06 + 0.2*1.46 = 0.048 + 0.292 = 0.340
    assert brier_if_correct(0.80) == pytest.approx(0.06, abs=1e-9)
    assert brier_if_wrong(0.80) == pytest.approx(1.46, abs=1e-9)
    assert expected_brier_item(0.80) == pytest.approx(0.340, abs=1e-9)


def test_aggregate_diagnostics():
    answers = [{"claim_id": f"c-{i:02d}", "verdict": "supported", "confidence": 0.90} for i in range(1, 31)]
    diag = compute_calibration_diagnostics(answers)
    assert diag["expected_correct_estimate"] == pytest.approx(27.0, abs=1e-6)
    assert diag["sensitivity_stress_test"]["2_lowest_conf_wrong_brier"] > diag["sensitivity_stress_test"]["all_correct_brier"]
