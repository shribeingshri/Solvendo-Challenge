"""Phase 4-5: Run offline adversarial dual-pass verification, substring guardrails, and trace logging."""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.claim_loader import load_and_validate_claims
from src.config import CLEAN_SOURCES_DIR, DUAL_PASS_PATH, MANIFEST_PATH
from src.defense import run_defense
from src.evidence_store import append_trace_event, archive_trace_if_exists
from src.guardrails import validate_manifest_guardrail, verify_quote_substring
from src.llm_client import GeminiClient
from src.prosecutor import run_prosecutor
from src.source_router import CLAIM_ROUTES


def main() -> int:
    parser = argparse.ArgumentParser(description="Run adversarial dual-pass verification")
    parser.add_argument(
        "--offline",
        action="store_true",
        default=False,
        help="Force deterministic offline mode even if GEMINI_API_KEY is set",
    )
    args = parser.parse_args()

    llm_client = None if args.offline else GeminiClient()
    if llm_client is not None and not llm_client.is_available():
        llm_client = None

    archive_trace_if_exists()

    claims = load_and_validate_claims()
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        manifest = json.load(f)

    manifest_errs = validate_manifest_guardrail(manifest, BASE_DIR)
    if manifest_errs:
        print("Manifest guardrail errors:", manifest_errs)
        return 1

    clean_cache: Dict[str, Dict[str, Any]] = {}
    for sid, entry in manifest.items():
        if entry.get("clean_path"):
            with open(BASE_DIR / entry["clean_path"], encoding="utf-8") as f:
                clean_cache[sid] = json.load(f)

    results = []
    quote_failures = 0

    for c in claims:
        cid = c["claim_id"]
        route = CLAIM_ROUTES[cid]
        clean_doc = clean_cache.get(route.source_id)
        src_sha = manifest.get(route.source_id, {}).get("sha256", "")
        src_art = manifest.get(route.source_id, {}).get("clean_path", "")

        t0 = time.perf_counter()
        pros = run_prosecutor(c, route, clean_doc, llm_client=llm_client)
        p_lat = int((time.perf_counter() - t0) * 1000)

        p_quote_ok = True
        p_offset = -1
        if pros["supporting_quote"] and clean_doc:
            p_quote_ok, p_offset = verify_quote_substring(pros["supporting_quote"], clean_doc["raw_text"])
            if not p_quote_ok:
                quote_failures += 1

        append_trace_event(
            stage="dual_pass_prosecutor",
            claim_id=cid,
            source_id=route.source_id,
            source_artifact=src_art,
            source_sha256=src_sha,
            model=pros.get("model", "deterministic-offline-v2"),
            prompt_hash=hashlib.sha256(c["claim"].encode("utf-8")).hexdigest()[:16],
            raw_response=pros,
            guardrails={"substring_match": p_quote_ok, "char_offset": p_offset},
            latency_ms=p_lat,
            extra={"execution_mode": pros.get("execution_mode", "deterministic_offline")},
        )

        t1 = time.perf_counter()
        defn = run_defense(c, route, clean_doc, llm_client=llm_client)
        d_lat = int((time.perf_counter() - t1) * 1000)

        d_quote_ok = True
        d_offset = -1
        if defn["counter_quote"] and clean_doc:
            d_quote_ok, d_offset = verify_quote_substring(defn["counter_quote"], clean_doc["raw_text"])
            if not d_quote_ok:
                quote_failures += 1

        append_trace_event(
            stage="dual_pass_defense",
            claim_id=cid,
            source_id=route.source_id,
            source_artifact=src_art,
            source_sha256=src_sha,
            model=defn.get("model", "deterministic-offline-v2"),
            prompt_hash=hashlib.sha256(c["claim"].encode("utf-8")).hexdigest()[:16],
            raw_response=defn,
            guardrails={"substring_match": d_quote_ok, "char_offset": d_offset},
            latency_ms=d_lat,
            extra={"execution_mode": defn.get("execution_mode", "deterministic_offline")},
        )

        # Determine suggested agreement status
        if pros["prosecutor_verdict"] == "supported" and defn["defense_verdict"] == "no_contradiction":
            agreement = "unanimous_supported"
        elif defn["defense_verdict"] == "contradicted":
            agreement = "contradicted_by_defense"
        elif defn["defense_verdict"] == "unverifiable":
            agreement = "tier3_unverifiable"
        else:
            agreement = "needs_review"

        results.append(
            {
                "claim_id": cid,
                "claim": c["claim"],
                "stated_source": c["stated_source"],
                "as_of": c["as_of"],
                "tier": route.tier,
                "source_id": route.source_id,
                "canonical_url": route.canonical_url,
                "source_sha256": src_sha,
                "prosecutor": pros,
                "defense": defn,
                "guardrails": {
                    "prosecutor_quote_match": p_quote_ok,
                    "prosecutor_char_offset": p_offset,
                    "defense_quote_match": d_quote_ok,
                    "defense_char_offset": d_offset,
                },
                "agreement": agreement,
            }
        )

    DUAL_PASS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(DUAL_PASS_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    counts = {}
    for r in results:
        counts[r["agreement"]] = counts.get(r["agreement"], 0) + 1
    print(f"Dual-pass complete for {len(results)} claims. Summary: {counts}, quote_failures={quote_failures}")
    return 1 if quote_failures else 0


if __name__ == "__main__":
    sys.exit(main())
