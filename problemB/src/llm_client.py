"""Optional Gemini REST API client with strict JSON schema validation."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional, Tuple

import requests


GEMINI_API_URL_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)
DEFAULT_GEMINI_MODEL = "gemini-2.5-pro"


class LLMUnavailableError(RuntimeError):
    """Raised when Gemini API credentials are not configured."""


class LLMResponseError(RuntimeError):
    """Raised when the Gemini API returns an HTTP, JSON, or schema error."""


def validate_json_against_schema(data: Any, schema: Dict[str, Any]) -> Tuple[bool, str]:
    """Validate a decoded JSON object against a minimal JSON Schema subset."""
    if not isinstance(data, dict):
        return False, f"expected JSON object, got {type(data).__name__}"

    required = schema.get("required", [])
    for key in required:
        if key not in data:
            return False, f"missing required field: {key}"

    properties = schema.get("properties", {})
    for key, prop_schema in properties.items():
        if key not in data:
            continue
        val = data[key]
        expected_type = prop_schema.get("type")
        if expected_type == "string" and not isinstance(val, str):
            return False, f"field {key!r} must be string"
        if expected_type == "number" and (
            isinstance(val, bool) or not isinstance(val, (int, float))
        ):
            return False, f"field {key!r} must be number"
        if expected_type == "array" and not isinstance(val, list):
            return False, f"field {key!r} must be array"
        if "enum" in prop_schema and val not in prop_schema["enum"]:
            return False, f"field {key!r} value {val!r} not in {prop_schema['enum']}"
        if expected_type == "number":
            if "minimum" in prop_schema and val < prop_schema["minimum"]:
                return False, f"field {key!r} below minimum {prop_schema['minimum']}"
            if "maximum" in prop_schema and val > prop_schema["maximum"]:
                return False, f"field {key!r} above maximum {prop_schema['maximum']}"

    return True, "ok"


class GeminiClient:
    """Stateless Gemini REST client reading GEMINI_API_KEY from environment."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: int = 30,
        session: Optional[Any] = None,
    ) -> None:
        raw_key = api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")
        self.api_key = raw_key.strip()
        self.model = model or os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        self.timeout = timeout
        self._session = session

    def is_available(self) -> bool:
        """Return True iff a non-empty API key is configured."""
        return bool(self.api_key)

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Call Gemini generateContent and validate JSON output against schema."""
        if not self.is_available():
            raise LLMUnavailableError("GEMINI_API_KEY is not set.")

        url = GEMINI_API_URL_TEMPLATE.format(model=self.model)
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
                "responseSchema": response_schema,
            },
        }
        poster = self._session.post if self._session is not None else requests.post
        try:
            resp = poster(
                url,
                params={"key": self.api_key},
                json=payload,
                timeout=self.timeout,
            )
        except Exception as exc:  # noqa: BLE001
            raise LLMResponseError(f"Gemini request failed: {exc}") from exc

        if getattr(resp, "status_code", None) != 200:
            body_preview = str(getattr(resp, "text", ""))[:200]
            raise LLMResponseError(
                f"Gemini HTTP {getattr(resp, 'status_code', 'unknown')}: {body_preview}"
            )

        try:
            body = resp.json()
            text = body["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(text)
        except Exception as exc:  # noqa: BLE001
            raise LLMResponseError(f"Malformed Gemini response payload: {exc}") from exc

        ok, msg = validate_json_against_schema(parsed, response_schema)
        if not ok:
            raise LLMResponseError(f"Gemini JSON failed schema validation: {msg}")
        return parsed
