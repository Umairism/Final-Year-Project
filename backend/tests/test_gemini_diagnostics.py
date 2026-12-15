"""
Tests for Gemini production diagnostics, safe categories, alias fallbacks, and error mappings.
"""
import asyncio
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from api.app import app
from api.config import Settings
from api.models.database import get_db
from api.routes import ai
from api.routes.auth import get_current_user
from api.services import gemini_service
from api.services.gemini_service import (
    GeminiNotConfiguredError,
    GeminiUpstreamError,
    derive_diagnostic_category,
    derive_retryable,
)


# --- 1. Key Whitespace Stripping & Alias Fallback Tests ---

def test_gemini_key_whitespace_stripping():
    """Whitespace-only key is treated as unset; surrounding whitespace is stripped."""
    s_whitespace = Settings(GEMINI_API_KEY="   \n\t  ")
    assert s_whitespace.GEMINI_API_KEY is None
    assert s_whitespace.gemini_key_source == "none"

    s_padded = Settings(GEMINI_API_KEY="  VALID_KEY_123  ")
    assert s_padded.GEMINI_API_KEY == "VALID_KEY_123"
    assert s_padded.gemini_key_source == "GEMINI_API_KEY"


def test_google_api_key_alias_fallback(monkeypatch):
    """Accepts GOOGLE_API_KEY when GEMINI_API_KEY is unset."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", "GOOGLE_FALLBACK_KEY")
    s = Settings()
    assert s.GEMINI_API_KEY == "GOOGLE_FALLBACK_KEY"
    assert s.gemini_key_source == "GOOGLE_API_KEY_ALIAS"


def test_gemini_api_key_takes_precedence_over_google_alias(monkeypatch):
    """GEMINI_API_KEY takes precedence when both are set."""
    monkeypatch.setenv("GEMINI_API_KEY", "PRIMARY_GEMINI_KEY")
    monkeypatch.setenv("GOOGLE_API_KEY", "SECONDARY_GOOGLE_KEY")
    s = Settings()
    assert s.GEMINI_API_KEY == "PRIMARY_GEMINI_KEY"
    assert s.gemini_key_source == "GEMINI_API_KEY"


# --- 2. Diagnostic Category & Retryable Derivation Tests ---

@pytest.mark.parametrize(
    "status_code,upstream_status,reason,expected_category,expected_retryable",
    [
        (401, None, None, "auth_or_permission", False),
        (403, "PERMISSION_DENIED", "API_KEY_SERVICE_BLOCKED", "auth_or_permission", False),
        (404, None, None, "model_not_found", False),
        (429, "RESOURCE_EXHAUSTED", "RATE_LIMIT_EXCEEDED", "quota_or_rate_limit", True),
        (500, None, None, "upstream_5xx", True),
        (502, "BAD_GATEWAY", None, "upstream_5xx", True),
        (503, "UNAVAILABLE", "MODEL_OVERLOADED", "upstream_5xx", True),
        (None, None, "timeout", "timeout", True),
        (None, None, "network_error", "network_error", True),
        (200, None, "NO_USABLE_TEXT", "unusable_response", False),
        (400, "INTERACTION_FAILED", "INTERACTION_FAILED", "unusable_response", False),
        (400, "API_KEY_INVALID", "API_KEY_INVALID", "auth_or_permission", False),
        (400, None, "API_KEY_INVALID", "auth_or_permission", False),
        (400, "INVALID_ARGUMENT", None, "unknown", False),
        (None, None, None, "unknown", False),
    ],
)
def test_diagnostic_category_and_retryable_mapping(
    status_code, upstream_status, reason, expected_category, expected_retryable
):
    category = derive_diagnostic_category(status_code, upstream_status, reason)
    retryable = derive_retryable(category)
    assert category == expected_category
    assert retryable == expected_retryable


def test_gemini_service_maps_categories_via_mock_transport(monkeypatch):
    """Mocked transport checks that GeminiUpstreamError carries safe category and retryable."""
    monkeypatch.setattr(
        gemini_service,
        "get_settings",
        lambda: SimpleNamespace(
            GEMINI_API_KEY="MOCK_TEST_KEY",
            GEMINI_MODEL="gemini-3.1-flash-lite",
            GEMINI_CONNECT_TIMEOUT_SECONDS=5,
            GEMINI_READ_TIMEOUT_SECONDS=5,
            GEMINI_WRITE_TIMEOUT_SECONDS=5,
            GEMINI_POOL_TIMEOUT_SECONDS=5,
            GEMINI_THINKING_LEVEL="low",
            GEMINI_MIN_OUTPUT_TOKENS=256,
        ),
    )

    original_client = httpx.AsyncClient

    # 404 Model Not Found
    def handler_404(request):
        return httpx.Response(404, json={"error": {"code": 404, "message": "models/xyz is not found"}})

    monkeypatch.setattr(
        gemini_service.httpx,
        "AsyncClient",
        lambda **kwargs: original_client(**{**kwargs, "transport": httpx.MockTransport(handler_404)}),
    )

    with pytest.raises(GeminiUpstreamError) as exc_info:
        asyncio.run(gemini_service.generate_text("system", "prompt"))
    assert exc_info.value.status_code == 404
    assert exc_info.value.category == "model_not_found"
    assert exc_info.value.retryable is False

    # 429 Quota Exceeded
    def handler_429(request):
        return httpx.Response(429, json={"error": {"code": 429, "status": "RESOURCE_EXHAUSTED"}})

    monkeypatch.setattr(
        gemini_service.httpx,
        "AsyncClient",
        lambda **kwargs: original_client(**{**kwargs, "transport": httpx.MockTransport(handler_429)}),
    )

    with pytest.raises(GeminiUpstreamError) as exc_info:
        asyncio.run(gemini_service.generate_text("system", "prompt"))
    assert exc_info.value.status_code == 429
    assert exc_info.value.category == "quota_or_rate_limit"
    assert exc_info.value.retryable is True


# --- 3. Route Tests: 409 gating, 503 not configured, 502 with category, providers ---

@pytest.fixture
def auth_overrides():
    previous = dict(app.dependency_overrides)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id="diag-user", email="diag@example.com", patient_id="P_DIAG",
        is_active=True, is_email_verified=True
    )
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_assistant_409_returns_before_gemini_invoked(auth_overrides, monkeypatch):
    """When patient has no vitals, 409 is returned immediately and Gemini is NEVER called."""
    mock_db = SimpleNamespace(
        query=lambda *args: SimpleNamespace(
            filter=lambda *args: SimpleNamespace(first=lambda: object())  # patient exists
        )
    )
    app.dependency_overrides[get_db] = lambda: mock_db
    monkeypatch.setattr(ai, "build_patient_context", lambda *args: None)  # no vitals!

    generate_mock = AsyncMock()
    monkeypatch.setattr(gemini_service, "generate_text", generate_mock)

    client = TestClient(app)
    response = client.post("/api/v1/ai/patient-assistant", json={"patient_id": "P_DIAG", "message": "hello"})

    assert response.status_code == 409
    assert response.json()["detail"] == {"error": "no_vitals", "message": "No vital readings are available."}
    generate_mock.assert_not_called()


def test_assistant_503_when_gemini_not_configured(auth_overrides, monkeypatch):
    """Returns 503 gemini_not_configured when key is absent."""
    mock_db = SimpleNamespace(
        query=lambda *args: SimpleNamespace(
            filter=lambda *args: SimpleNamespace(first=lambda: object())
        )
    )
    app.dependency_overrides[get_db] = lambda: mock_db
    monkeypatch.setattr(ai, "build_patient_context", lambda *args: {"data_as_of": "2026-01-01T00:00:00Z", "data_freshness_seconds": 10, "latest": {"status": "normal"}, "is_simulated_data": False})

    async def raise_not_configured(*args, **kwargs):
        raise GeminiNotConfiguredError()

    monkeypatch.setattr(gemini_service, "generate_text", raise_not_configured)

    client = TestClient(app)
    response = client.post("/api/v1/ai/patient-assistant", json={"patient_id": "P_DIAG", "message": "hello"})

    assert response.status_code == 503
    assert response.json()["detail"]["error"] == "gemini_not_configured"


def test_assistant_502_surfaces_category_and_retryable(auth_overrides, monkeypatch):
    """Returns 502 with category and retryable on upstream failure."""
    mock_db = SimpleNamespace(
        query=lambda *args: SimpleNamespace(
            filter=lambda *args: SimpleNamespace(first=lambda: object())
        )
    )
    app.dependency_overrides[get_db] = lambda: mock_db
    monkeypatch.setattr(ai, "build_patient_context", lambda *args: {"data_as_of": "2026-01-01T00:00:00Z", "data_freshness_seconds": 10, "latest": {"status": "normal"}, "is_simulated_data": False})

    async def raise_upstream(*args, **kwargs):
        raise GeminiUpstreamError(
            status_code=429,
            upstream_status="RESOURCE_EXHAUSTED",
            reason="RATE_LIMIT_EXCEEDED",
            category="quota_or_rate_limit",
            retryable=True,
        )

    monkeypatch.setattr(gemini_service, "generate_text", raise_upstream)

    client = TestClient(app)
    response = client.post("/api/v1/ai/patient-assistant", json={"patient_id": "P_DIAG", "message": "hello"})

    assert response.status_code == 502
    detail = response.json()["detail"]
    assert detail["error"] == "gemini_upstream_error"
    assert detail["message"] == "Gemini upstream request failed."
    assert detail["category"] == "quota_or_rate_limit"
    assert detail["retryable"] is True


def test_ai_providers_configured_status(auth_overrides, monkeypatch):
    """GET /api/v1/ai/providers reflects configured true/false accurately."""
    # When GEMINI_API_KEY is present
    monkeypatch.setattr(ai, "get_settings", lambda: SimpleNamespace(
        OPENAI_API_KEY=None, OPENAI_MODEL="gpt-4o-mini",
        GEMINI_API_KEY="PRESENT_KEY", GEMINI_MODEL="gemini-3.1-flash-lite"
    ))
    client = TestClient(app)
    res_configured = client.get("/api/v1/ai/providers")
    assert res_configured.status_code == 200
    assert res_configured.json()["gemini"]["configured"] is True
    assert res_configured.json()["gemini"]["model"] == "gemini-3.1-flash-lite"

    # When GEMINI_API_KEY is unset
    monkeypatch.setattr(ai, "get_settings", lambda: SimpleNamespace(
        OPENAI_API_KEY=None, OPENAI_MODEL="gpt-4o-mini",
        GEMINI_API_KEY=None, GEMINI_MODEL="gemini-3.1-flash-lite"
    ))
    res_unconfigured = client.get("/api/v1/ai/providers")
    assert res_unconfigured.status_code == 200
    assert res_unconfigured.json()["gemini"]["configured"] is False
