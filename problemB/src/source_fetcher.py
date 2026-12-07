"""Canonical primary-source fetcher with allowlist, anti-bot, and manifest tracking (Phase 3)."""
import time
from pathlib import Path
from typing import Dict, Tuple
from urllib.parse import urlparse

import requests

from src.config import ALLOWED_DOMAINS
from src.evidence_store import sha256_bytes, utc_now_iso

ANTIBOT_MARKERS = (
    "cf-browser-verification",
    "attention required! | cloudflare",
    "checking your browser before accessing",
    "just a moment...",
    "request unsuccessful. incapsula",
    "enable javascript and cookies to continue",
)


class SourceFetchError(RuntimeError):
    """Raised when a source violates domain allowlist, HTTP status, or anti-bot checks."""


def validate_domain_allowlist(url: str, allowlist: Tuple[str, ...] = ALLOWED_DOMAINS) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise SourceFetchError(f"Disallowed URL scheme: {parsed.scheme!r} in {url}")
    host = (parsed.hostname or "").lower()
    if host not in allowlist:
        raise SourceFetchError(f"Domain {host!r} not in allowlist: {allowlist}")
    return host


def is_antibot_or_error_page(content: bytes, final_url: str, parser_type: str) -> str | None:
    if parser_type == "pdf_text":
        if not content.lstrip().startswith(b"%PDF"):
            return "Expected PDF bytes (%PDF header missing)"
        return None
    low_url = final_url.lower()
    if "pagenotfound" in low_url or "404" in low_url:
        return f"Redirected to error page: {final_url}"
    sample = content[:16384].decode("utf-8", errors="ignore").lower()
    for marker in ANTIBOT_MARKERS:
        if marker in sample:
            return f"Detected anti-bot/error marker: {marker!r}"
    if len(content) < 500:
        return f"Suspiciously small HTML response ({len(content)} bytes)"
    return None


def fetch_source_bytes(
    url: str,
    parser_type: str,
    timeout: int = 25,
) -> Dict[str, object]:
    """Fetch a single URL, validate allowlist, HTTP 200, and anti-bot/DOM invariants."""
    validate_domain_allowlist(url)
    t0 = time.perf_counter()
    resp = requests.get(
        url,
        timeout=timeout,
        allow_redirects=True,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        },
    )
    latency_ms = int((time.perf_counter() - t0) * 1000)

    if resp.status_code != 200:
        raise SourceFetchError(f"HTTP {resp.status_code} for {url}")

    validate_domain_allowlist(resp.url)
    bad = is_antibot_or_error_page(resp.content, resp.url, parser_type)
    if bad:
        raise SourceFetchError(bad)

    return {
        "url": url,
        "final_url": resp.url,
        "http_status": resp.status_code,
        "retrieved_at": utc_now_iso(),
        "content": resp.content,
        "sha256": sha256_bytes(resp.content),
        "latency_ms": latency_ms,
    }
