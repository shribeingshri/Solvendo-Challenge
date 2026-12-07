"""Append-only structured JSONL audit trace and provenance helpers (Phase 7)."""
import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from src.config import TRACE_PATH


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def append_trace_event(
    stage: str,
    claim_id: Optional[str] = None,
    source_id: Optional[str] = None,
    source_artifact: Optional[str] = None,
    source_sha256: Optional[str] = None,
    model: Optional[str] = None,
    prompt_hash: Optional[str] = None,
    raw_response: Any = None,
    guardrails: Optional[Dict[str, Any]] = None,
    latency_ms: Optional[int] = None,
    error: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
    trace_path: Path = TRACE_PATH,
) -> Dict[str, Any]:
    """Append a single structured JSONL event to audit/trace.jsonl."""
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    record: Dict[str, Any] = {
        "trace_id": f"tr-{uuid.uuid4().hex[:12]}",
        "timestamp": utc_now_iso(),
        "stage": stage,
    }
    if claim_id is not None:
        record["claim_id"] = claim_id
    if source_id is not None:
        record["source_id"] = source_id
    if source_artifact is not None:
        record["source_artifact"] = source_artifact
    if source_sha256 is not None:
        record["source_sha256"] = source_sha256
    if model is not None:
        record["model"] = model
    if prompt_hash is not None:
        record["prompt_hash"] = prompt_hash
    if raw_response is not None:
        record["raw_response"] = raw_response
    if guardrails is not None:
        record["guardrails"] = guardrails
    if latency_ms is not None:
        record["latency_ms"] = latency_ms
    if error is not None:
        record["error"] = error
    if extra:
        record.update(extra)

    with open(trace_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def archive_trace_if_exists(trace_path: Path = TRACE_PATH) -> Optional[Path]:
    """Move an existing trace.jsonl into audit/archive/ to prevent duplicate runs."""
    if not trace_path.exists() or trace_path.stat().st_size == 0:
        return None
    archive_dir = trace_path.parent / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = archive_dir / f"trace_{stamp}.jsonl"
    idx = 1
    while dest.exists():
        dest = archive_dir / f"trace_{stamp}_{idx}.jsonl"
        idx += 1
    trace_path.replace(dest)
    return dest
