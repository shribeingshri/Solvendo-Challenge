"""Phase 3: Fetch, hash, validate, and parse all 9 canonical primary sources."""
import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.config import CLEAN_SOURCES_DIR, CUTOFF_DATE, MANIFEST_PATH, RAW_SOURCES_DIR
from src.evidence_store import append_trace_event
from src.source_fetcher import fetch_source_bytes
from src.source_parser import parse_source_content
from src.source_router import CANONICAL_SOURCES, CLAIM_ROUTES


def main() -> int:
    RAW_SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    CLEAN_SOURCES_DIR.mkdir(parents=True, exist_ok=True)

    # Map source_id -> list of claim_ids
    src_to_claims = {sid: [] for sid in CANONICAL_SOURCES}
    for cid, route in sorted(CLAIM_ROUTES.items()):
        if route.source_id in src_to_claims:
            src_to_claims[route.source_id].append(cid)

    manifest = {}
    failures = 0

    for sid, spec in CANONICAL_SOURCES.items():
        raw_path = RAW_SOURCES_DIR / spec.raw_filename
        clean_path = CLEAN_SOURCES_DIR / spec.clean_filename
        try:
            fetched = fetch_source_bytes(spec.url, spec.parser_type)
            raw_path.write_bytes(fetched["content"])

            append_trace_event(
                stage="source_fetch",
                source_id=sid,
                source_artifact=f"sources/raw/{spec.raw_filename}",
                source_sha256=fetched["sha256"],
                latency_ms=fetched["latency_ms"],
                extra={"http_status": fetched["http_status"], "final_url": fetched["final_url"]},
            )

            parsed = parse_source_content(
                fetched["content"], spec.parser_type, sid, spec.url, cutoff=CUTOFF_DATE
            )
            with open(clean_path, "w", encoding="utf-8") as f:
                json.dump(parsed, f, indent=2, ensure_ascii=False)

            manifest[sid] = {
                "source_id": sid,
                "institution": spec.institution,
                "url": spec.url,
                "final_url": fetched["final_url"],
                "http_status": fetched["http_status"],
                "retrieved_at": fetched["retrieved_at"],
                "local_path": f"sources/raw/{spec.raw_filename}",
                "clean_path": f"sources/clean/{spec.clean_filename}",
                "sha256": fetched["sha256"],
                "parser": spec.parser_type,
                "validation_status": "valid",
                "claim_ids": src_to_claims[sid],
            }

            append_trace_event(
                stage="source_parse",
                source_id=sid,
                source_artifact=f"sources/clean/{spec.clean_filename}",
                source_sha256=fetched["sha256"],
                guardrails={"dom_valid": True, "cutoff": CUTOFF_DATE},
            )
            print(f"[OK] {sid}: HTTP {fetched['http_status']}, sha256={fetched['sha256'][:12]}..., claims={src_to_claims[sid]}")

        except Exception as exc:
            failures += 1
            manifest[sid] = {
                "source_id": sid,
                "institution": spec.institution,
                "url": spec.url,
                "http_status": None,
                "retrieved_at": None,
                "local_path": None,
                "clean_path": None,
                "sha256": None,
                "parser": spec.parser_type,
                "validation_status": f"failed: {exc}",
                "claim_ids": src_to_claims[sid],
            }
            append_trace_event(
                stage="source_fetch_error",
                source_id=sid,
                error=str(exc),
            )
            print(f"[FAIL] {sid}: {exc}")

    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(f"Saved manifest to {MANIFEST_PATH} ({len(manifest) - failures}/{len(manifest)} valid)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
