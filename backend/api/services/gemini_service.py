import asyncio
import json
import logging
import random
import re
import urllib.parse
from typing import Optional

import httpx

from api.config import get_settings

LOGGER_NAME = "healsense.gemini"
logger = logging.getLogger(LOGGER_NAME)


class GeminiNotConfiguredError(Exception):
    pass


class GeminiUpstreamError(Exception):
    def __init__(self, message="Gemini request failed", *, status_code=None,
                 upstream_status=None, reason=None, category=None, retryable=None, attempts=1):
        super().__init__(message)
        self.status_code = status_code
        self.upstream_status = upstream_status
        self.reason = reason
        self.category = category or derive_diagnostic_category(status_code, upstream_status, reason)
        self.retryable = retryable if retryable is not None else derive_retryable(self.category)
        self.attempts = attempts


def _safe_code(value, key):
    """Only bounded status identifiers, never free text or credential values."""
    if (isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", value)
            and key not in value):
        return value
    return None


def derive_diagnostic_category(
    status_code: Optional[int],
    upstream_status: Optional[str],
    reason: Optional[str],
) -> str:
    """
    Derives exactly one diagnostic category:
    auth_or_permission | model_not_found | quota_or_rate_limit |
    upstream_5xx | timeout | network_error | unusable_response | unknown
    """
    if reason == "timeout":
        return "timeout"
    if reason == "network_error":
        return "network_error"
    if reason in ("NO_USABLE_TEXT", "INTERACTION_FAILED"):
        return "unusable_response"

    if status_code in (401, 403):
        return "auth_or_permission"
    if status_code == 404:
        return "model_not_found"
    if status_code == 429:
        return "quota_or_rate_limit"
    if status_code is not None and 500 <= status_code < 600:
        return "upstream_5xx"

    if status_code == 400:
        auth_indicators = {
            "API_KEY_INVALID",
            "API_KEY_SERVICE_BLOCKED",
            "PERMISSION_DENIED",
            "KEY_EXPIRED",
            "UNAUTHENTICATED",
            "CONSUMER_INVALID",
        }
        if (upstream_status and upstream_status.upper() in auth_indicators) or (
            reason and reason.upper() in auth_indicators
        ):
            return "auth_or_permission"
        return "unknown"

    return "unknown"


def derive_retryable(category: str) -> bool:
    """True only for quota_or_rate_limit, upstream_5xx, timeout, network_error."""
    return category in {
        "quota_or_rate_limit",
        "upstream_5xx",
        "timeout",
        "network_error",
    }


def _upstream_error(*, status_code=None, upstream_status=None, reason=None, metadata=None, attempts=1):
    category = derive_diagnostic_category(status_code, upstream_status, reason)
    retryable = derive_retryable(category)
    if metadata is None:
        logger.warning("status_code=%s upstream_status=%s reason=%s",
                       status_code, upstream_status, reason)
    else:
        logger.warning("status_code=%s upstream_status=%s reason=%s metadata=%s",
                       status_code, upstream_status, reason, json.dumps(metadata, sort_keys=True))
    err = GeminiUpstreamError(status_code=status_code,
                              upstream_status=upstream_status,
                              reason=reason,
                              category=category,
                              retryable=retryable,
                              attempts=attempts)
    err.__suppress_context__ = True
    return err


def _response_metadata(data, key=""):
    """Allowlisted structure and numeric usage metadata only; never arbitrary text."""
    data = data if isinstance(data, dict) else {}
    feedback = data.get("promptFeedback")
    block_reason = None
    if isinstance(feedback, dict):
        block_reason = _safe_code(feedback.get("blockReason"), key)

    candidates = data.get("candidates")
    finish_reasons = []
    part_kinds = []
    if isinstance(candidates, list):
        for c in candidates:
            if isinstance(c, dict):
                if fr := _safe_code(c.get("finishReason"), key):
                    finish_reasons.append(fr)
                content = c.get("content")
                if isinstance(content, dict):
                    parts = content.get("parts")
                    if isinstance(parts, list):
                        for p in parts:
                            if isinstance(p, dict):
                                if p.get("thought") is True:
                                    part_kinds.append("thought")
                                elif "text" in p and isinstance(p["text"], str):
                                    part_kinds.append("text")
                                else:
                                    part_kinds.append("other")

    usage_metadata = data.get("usageMetadata")
    usage_counts = {}
    if isinstance(usage_metadata, dict):
        token_fields = (
            "promptTokenCount",
            "candidatesTokenCount",
            "thoughtsTokenCount",
            "cachedContentTokenCount",
            "totalTokenCount",
        )
        for name in token_fields:
            val = usage_metadata.get(name)
            if type(val) is int and val >= 0:
                usage_counts[name] = val

    meta = {
        "finish_reasons": finish_reasons[:10],
        "part_kinds": part_kinds[:100],
        "usage": usage_counts,
    }
    if block_reason:
        meta["block_reason"] = block_reason
    return meta


def _extract_text(data):
    """Collect only model candidate text parts; skip thought text and echo inputs."""
    if not isinstance(data, dict):
        return ""
    candidates = data.get("candidates")
    if not isinstance(candidates, list):
        return ""
    text_parts = []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        content = candidate.get("content")
        if not isinstance(content, dict):
            continue
        parts = content.get("parts")
        if not isinstance(parts, list):
            continue
        for part in parts:
            if not isinstance(part, dict):
                continue
            if part.get("thought") is True:
                continue
            text = part.get("text")
            if isinstance(text, str):
                text_parts.append(text)
    return "".join(text_parts).strip()


async def generate_text(system_prompt, user_prompt, *, max_output_tokens=512, temperature=0.2):
    """Generate text using Google Gemini generateContent API.

    Honours temperature, maxOutputTokens, and thinkingConfig (when valid).
    Retries transient upstream errors with bounded exponential backoff.
    """
    settings = get_settings()
    key = settings.GEMINI_API_KEY
    if not key:
        raise GeminiNotConfiguredError()

    encoded_model = urllib.parse.quote(settings.GEMINI_MODEL, safe="")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{encoded_model}:generateContent"

    body = {
        "contents": [
            {"role": "user", "parts": [{"text": user_prompt}]}
        ],
        "generationConfig": {
            "maxOutputTokens": max(max_output_tokens, settings.GEMINI_MIN_OUTPUT_TOKENS),
            "temperature": temperature,
        },
    }

    level = (settings.GEMINI_THINKING_LEVEL or "").strip().lower()
    if level in {"minimal", "low", "medium", "high"}:
        body["generationConfig"]["thinkingConfig"] = {
            "thinkingLevel": level,
            "includeThoughts": False,
        }

    if system_prompt and system_prompt.strip():
        body["systemInstruction"] = {
            "parts": [{"text": system_prompt}]
        }

    timeout = httpx.Timeout(
        connect=settings.GEMINI_CONNECT_TIMEOUT_SECONDS,
        read=settings.GEMINI_READ_TIMEOUT_SECONDS,
        write=settings.GEMINI_WRITE_TIMEOUT_SECONDS,
        pool=settings.GEMINI_POOL_TIMEOUT_SECONDS,
    )
    headers = {
        "x-goog-api-key": key,
        "Content-Type": "application/json",
    }

    max_attempts = max(1, min(5, getattr(settings, "GEMINI_MAX_ATTEMPTS", 3)))
    base_delay = max(0.0, getattr(settings, "GEMINI_RETRY_BASE_DELAY_SECONDS", 0.75))
    max_delay = max(base_delay, getattr(settings, "GEMINI_RETRY_MAX_DELAY_SECONDS", 4.0))

    for attempt in range(1, max_attempts + 1):
        status_code = upstream_status = reason = None
        metadata = None
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.post(url, json=body, headers=headers)
        except httpx.TimeoutException:
            reason = "timeout"
        except httpx.RequestError:
            reason = "network_error"
        else:
            if response.status_code >= 400:
                status_code = response.status_code
                try:
                    error = response.json().get("error", {})
                    if isinstance(error, dict):
                        upstream_status = (_safe_code(error.get("status"), key)
                                           or _safe_code(error.get("code"), key))
                        details = error.get("details", [])
                        if isinstance(details, list):
                            reason = next((code for detail in details if isinstance(detail, dict)
                                           if (code := _safe_code(detail.get("reason"), key))), None)
                except (ValueError, AttributeError):
                    pass
            else:
                try:
                    data = response.json()
                except ValueError:
                    raise _upstream_error(status_code=response.status_code, reason="NO_USABLE_TEXT",
                                          metadata=_response_metadata(None, key), attempts=attempt) from None

                text = _extract_text(data)
                if not text:
                    raise _upstream_error(status_code=response.status_code, reason="NO_USABLE_TEXT",
                                          metadata=_response_metadata(data, key), attempts=attempt)
                return text

        category = derive_diagnostic_category(status_code, upstream_status, reason)
        is_transient = (status_code in {429, 500, 502, 503, 504}) or (reason in {"timeout", "network_error"})

        if is_transient and attempt < max_attempts:
            delay = min(base_delay * (2 ** (attempt - 1)) + random.uniform(0.0, 0.1 * base_delay), max_delay)
            logger.info("Retrying Gemini request: attempt=%s/%s status_code=%s reason=%s category=%s delay_ms=%s",
                        attempt, max_attempts, status_code, reason, category, int(delay * 1000))
            await asyncio.sleep(delay)
            continue

        raise _upstream_error(status_code=status_code,
                              upstream_status=upstream_status,
                              reason=reason,
                              metadata=metadata,
                              attempts=attempt)
