"""Tests for domain allowlist, anti-bot detection, hashing, and cutoff enforcement."""
import pytest

from src.evidence_store import sha256_bytes
from src.source_fetcher import SourceFetchError, is_antibot_or_error_page, validate_domain_allowlist
from src.source_parser import is_on_or_before_cutoff, parse_action_date_iso


def test_domain_allowlist():
    assert validate_domain_allowlist("https://treaties.un.org/Pages/ViewDetails.aspx") == "treaties.un.org"
    with pytest.raises(SourceFetchError):
        validate_domain_allowlist("https://random-blog.example.com/article")
    with pytest.raises(SourceFetchError):
        validate_domain_allowlist("ftp://treaties.un.org/file")


def test_antibot_and_pdf_detection():
    assert is_antibot_or_error_page(b"<html>cf-browser-verification</html>", "https://un.org", "untc_html") is not None
    assert is_antibot_or_error_page(b"<html><body>" + b"x" * 600 + b"</body></html>", "https://treaties.un.org/PageNotFound.aspx", "untc_html") is not None
    assert is_antibot_or_error_page(b"not a pdf", "https://icc-cpi.int/a.pdf", "pdf_text") is not None
    assert is_antibot_or_error_page(b"%PDF-1.7 ...", "https://icc-cpi.int/a.pdf", "pdf_text") is None


def test_sha256_and_cutoff():
    assert sha256_bytes(b"hello") == "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    assert parse_action_date_iso("7 Jul 2026 a") == "2026-07-07"
    assert is_on_or_before_cutoff("2026-12-04", "2026-12-04") is True
    assert is_on_or_before_cutoff("2026-12-05", "2026-12-04") is False
