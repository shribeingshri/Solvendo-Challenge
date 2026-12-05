"""Unit tests for normalization (Section 6 & Section 15 traps)."""
from src.normalize import (
    normalize_address,
    normalize_city,
    normalize_jurisdiction,
    normalize_name,
    normalize_registry_ref,
    parse_date,
)

TOKEN_MAP = {"inds": "industries", "bros": "brothers", "engg": "engineering"}
CITY_MAP = {"bombay": "mumbai", "munchen": "munich", "abu": "abu dhabi"}


def test_name_accents_punct_ampersand():
    r = normalize_name("Café & Sons, Co., Ltd.", TOKEN_MAP)
    assert r["name_core"] == "cafe and sons"
    assert r["legal_form"] == "co_ltd"
    assert r["tokens_core"] == ["cafe", "and", "sons"]
    assert r["initials"] == "cas"


def test_legal_suffix_variants():
    r1 = normalize_name("Yoravi Agro Private Limited", TOKEN_MAP)
    r2 = normalize_name("YORAVI AGRO PVT LTD", TOKEN_MAP)
    assert r1["name_core"] == r2["name_core"] == "yoravi agro"
    assert r1["legal_form"] == r2["legal_form"] == "pvt_ltd"
    assert r2["is_all_caps"] is True
    assert r1["is_all_caps"] is False


def test_token_map_and_stopwords():
    r = normalize_name("The Loresh Bros. Inds. F.Z.E.", TOKEN_MAP)
    assert r["name_core"] == "loresh brothers industries"
    assert r["legal_form"] == "fze"
    assert r["has_abbrev_token"] is True
    assert r["n_core_tokens"] == 3


def test_empty_name():
    r = normalize_name("   ", TOKEN_MAP)
    assert r["name_core"] == ""
    assert r["tokens_core"] == []
    assert r["n_core_tokens"] == 0
    assert r["legal_form"] == ""


def test_jurisdiction_and_city():
    assert normalize_jurisdiction(" de ") == "DE"
    assert normalize_jurisdiction("") == ""
    assert normalize_city("Munchen", CITY_MAP) == ("munich", "muni")
    assert normalize_city("ABU", CITY_MAP) == ("abu dhabi", "abu ")
    assert normalize_city("", CITY_MAP) == ("", "")


def test_address_normalization():
    norm, nums, streets = normalize_address("241 Ind. Est., St. Mary Rd")
    assert "industrial" in streets
    assert "estate" in streets
    assert "road" in streets
    assert "241" in nums
    assert norm != ""


def test_date_parsing_and_ambiguity():
    assert parse_date("") == (0, 0, 0, 0, 0, "none")
    assert parse_date("N/A") == (0, 0, 0, 0, 0, "none")
    assert parse_date("1992") == (1992, 0, 0, 0, 0, "year")
    assert parse_date("2004-11-10") == (2004, 11, 10, 0, 0, "full")
    assert parse_date("21 Jun 1956") == (1956, 6, 21, 0, 0, "full")
    assert parse_date("25/09/1965") == (1965, 9, 25, 0, 0, "full")
    assert parse_date("04/15/1986") == (1986, 4, 15, 0, 0, "full")
    # Ambiguous 04/12/2004 -> both (12, 4) and (4, 12)
    y, m1, d1, m2, d2, prec = parse_date("04/12/2004")
    assert (y, prec) == (2004, "full")
    assert {(m1, d1), (m2, d2)} == {(12, 4), (4, 12)}


def test_registry_ref_preserves_leading_zeros():
    clean, body = normalize_registry_ref("A0012345")
    assert clean == "A0012345"
    assert body == "0012345"
