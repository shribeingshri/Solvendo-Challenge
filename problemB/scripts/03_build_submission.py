"""Phase 10: Build answers.json, claims_check.json, and hitl_workbench.html."""
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.submission_builder import build_submission


def main() -> int:
    res = build_submission()
    diag = res["calibration_diagnostics"]
    print(f"Built answers.json ({res['n_claims']} answers) and claims_check.json.")
    print(f"Human locked: {res['human_locked_count']}/30 | Suggested (unreviewed): {res['unreviewed_suggested_count']}/30")
    print(f"Estimated expected_correct={diag['expected_correct_estimate']}, expected_brier={diag['expected_brier_estimate']}")
    print(f"Verdict breakdown: {diag['verdict_breakdown']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
