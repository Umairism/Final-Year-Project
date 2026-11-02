import asyncio
import json
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from api.app import app
from api.models.database import get_db
from api.routes import ai
from api.routes.auth import get_current_user
from api.services import gemini_service


@pytest.fixture(autouse=True)
def instant_sleep(monkeypatch):
    """Ensure tests run without waiting for real backoff delays."""
    sleep_mock = AsyncMock()
    monkeypatch.setattr(gemini_service.asyncio, "sleep", sleep_mock)
    return sleep_mock


@pytest.fixture
def mock_google(monkeypatch):
    monkeypatch.setattr(gemini_service, 'get_settings', lambda: SimpleNamespace(
        GEMINI_API_KEY='TEST_KEY_SENTINEL', GEMINI_MODEL='test-model',
        GEMINI_CONNECT_TIMEOUT_SECONDS=7, GEMINI_READ_TIMEOUT_SECONDS=83,
        GEMINI_WRITE_TIMEOUT_SECONDS=23, GEMINI_POOL_TIMEOUT_SECONDS=9,
        GEMINI_THINKING_LEVEL='low', GEMINI_MIN_OUTPUT_TOKENS=256,
        GEMINI_MAX_ATTEMPTS=3, GEMINI_RETRY_BASE_DELAY_SECONDS=0.75,
        GEMINI_RETRY_MAX_DELAY_SECONDS=4.0))
    original_client = httpx.AsyncClient

    def install(handler):
        monkeypatch.setattr(gemini_service.httpx, 'AsyncClient',
                            lambda **kwargs: original_client(
                                transport=httpx.MockTransport(handler), **kwargs))
    return install


def test_success_preserves_body_and_header(mock_google):
    def handler(request):
        assert request.headers['x-goog-api-key'] == 'TEST_KEY_SENTINEL'
        assert 'TEST_KEY_SENTINEL' not in str(request.url)
        assert str(request.url) == 'https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent'
        assert 'Api-Revision' not in request.headers
        assert request.headers['Content-Type'] == 'application/json'
        assert request.extensions['timeout'] == {'connect': 7, 'read': 83, 'write': 23, 'pool': 9}
        assert json.loads(request.content) == {
            'contents': [{'role': 'user', 'parts': [{'text': 'prompt'}]}],
            'generationConfig': {
                'maxOutputTokens': 256,
                'temperature': 0.2,
                'thinkingConfig': {'thinkingLevel': 'low', 'includeThoughts': False},
            },
            'systemInstruction': {'parts': [{'text': 'system'}]},
        }
        return httpx.Response(200, json={
            'candidates': [
                {
                    'content': {
                        'parts': [
                            {'text': 'PRIVATE_THOUGHT', 'thought': True},
                            {'text': '  O'},
                            {'text': 'K  '},
                        ]
                    }
                }
            ]
        })

    mock_google(handler)
    assert asyncio.run(gemini_service.generate_text('system', 'prompt', max_output_tokens=16)) == 'OK'


@pytest.mark.parametrize('thinking_input,expected_level', [
    ('LOW', 'low'),
    ('medium', 'medium'),
    ('HIGH', 'high'),
    ('minimal', 'minimal'),
])
def test_thinking_level_normalization(mock_google, monkeypatch, thinking_input, expected_level):
    def handler(request):
        body = json.loads(request.content)
        assert body['generationConfig']['thinkingConfig'] == {
            'thinkingLevel': expected_level,
            'includeThoughts': False,
        }
        return httpx.Response(200, json={'candidates': [{'content': {'parts': [{'text': 'OK'}]}}]})

    mock_google(handler)
    monkeypatch.setattr(gemini_service, 'get_settings', lambda: SimpleNamespace(
        GEMINI_API_KEY='TEST_KEY', GEMINI_MODEL='test-model',
        GEMINI_CONNECT_TIMEOUT_SECONDS=5, GEMINI_READ_TIMEOUT_SECONDS=5,
        GEMINI_WRITE_TIMEOUT_SECONDS=5, GEMINI_POOL_TIMEOUT_SECONDS=5,
        GEMINI_THINKING_LEVEL=thinking_input, GEMINI_MIN_OUTPUT_TOKENS=256,
        GEMINI_MAX_ATTEMPTS=1, GEMINI_RETRY_BASE_DELAY_SECONDS=0.1,
        GEMINI_RETRY_MAX_DELAY_SECONDS=1.0))
    assert asyncio.run(gemini_service.generate_text('system', 'prompt')) == 'OK'


def test_invalid_thinking_level_omits_config(mock_google, monkeypatch):
    def handler(request):
        body = json.loads(request.content)
        assert 'thinkingConfig' not in body['generationConfig']
        return httpx.Response(200, json={'candidates': [{'content': {'parts': [{'text': 'OK'}]}}]})

    mock_google(handler)
    monkeypatch.setattr(gemini_service, 'get_settings', lambda: SimpleNamespace(
        GEMINI_API_KEY='TEST_KEY', GEMINI_MODEL='test-model',
        GEMINI_CONNECT_TIMEOUT_SECONDS=5, GEMINI_READ_TIMEOUT_SECONDS=5,
        GEMINI_WRITE_TIMEOUT_SECONDS=5, GEMINI_POOL_TIMEOUT_SECONDS=5,
        GEMINI_THINKING_LEVEL='invalid_level', GEMINI_MIN_OUTPUT_TOKENS=256,
        GEMINI_MAX_ATTEMPTS=1, GEMINI_RETRY_BASE_DELAY_SECONDS=0.1,
        GEMINI_RETRY_MAX_DELAY_SECONDS=1.0))
    assert asyncio.run(gemini_service.generate_text('system', 'prompt')) == 'OK'


def test_custom_temperature_honored(mock_google):
    def handler(request):
        body = json.loads(request.content)
        assert body['generationConfig']['temperature'] == 0.75
        return httpx.Response(200, json={'candidates': [{'content': {'parts': [{'text': 'OK'}]}}]})

    mock_google(handler)
    assert asyncio.run(gemini_service.generate_text('system', 'prompt', temperature=0.75)) == 'OK'


@pytest.mark.parametrize('status,upstream,reason', [
    (403, 'PERMISSION_DENIED', 'API_KEY_SERVICE_BLOCKED'),
    (503, 'UNAVAILABLE', 'MODEL_OVERLOADED'),
])
def test_http_attributes_and_single_safe_warning(mock_google, caplog, status, upstream, reason):
    mock_google(lambda request: httpx.Response(status, json={'error': {
        'code': status, 'status': upstream,
        'message': 'TEST_KEY_SENTINEL PRIVATE_BODY PRIVATE_PROMPT',
        'details': [{'reason': reason}],
    }}))
    with caplog.at_level(logging.WARNING, logger=gemini_service.LOGGER_NAME):
        with pytest.raises(gemini_service.GeminiUpstreamError) as caught:
            asyncio.run(gemini_service.generate_text('system', 'PRIVATE_PROMPT'))
    error = caught.value
    assert (error.status_code, error.upstream_status, error.reason) == (
        status, upstream, reason)
    records = [r for r in caplog.records if r.name == gemini_service.LOGGER_NAME]
    assert len(records) == 1
    assert records[0].getMessage() == (
        f'status_code={status} upstream_status={upstream} reason={reason}')
    assert records[0].exc_info is None
    for secret in ('TEST_KEY_SENTINEL', 'PRIVATE_BODY', 'PRIVATE_PROMPT'):
        assert secret not in caplog.text + str(error)


@pytest.mark.parametrize('status,upstream', [(403, 'PERMISSION_DENIED'), (503, 'UNAVAILABLE')])
def test_http_api_response_remains_sanitized(mock_google, monkeypatch, status, upstream):
    mock_google(lambda request: httpx.Response(status, json={'error': {
        'code': status, 'status': upstream, 'message': 'TEST_KEY_SENTINEL PRIVATE_BODY',
    }}))
    database = SimpleNamespace(query=lambda *args: SimpleNamespace(
        filter=lambda *args: SimpleNamespace(first=lambda: object())))
    previous = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = lambda: database
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id='gemini-test-user', email='gemini@example.com', patient_id='mock',
        is_active=True, is_email_verified=True)
    monkeypatch.setattr(ai, 'build_patient_context', lambda *args: {'available': True})
    monkeypatch.setattr(ai, 'build_user_prompt', lambda *args: 'PRIVATE_PROMPT')
    try:
        response = TestClient(app).post('/api/v1/ai/patient-assistant',
                                       json={'patient_id': 'mock', 'message': 'test'})
        assert response.status_code == 502
        expected_cat = 'auth_or_permission' if status == 403 else 'upstream_5xx'
        expected_ret = False if status == 403 else True
        assert response.json() == {'detail': {
            'error': 'gemini_upstream_error', 'message': 'Gemini upstream request failed.',
            'category': expected_cat, 'retryable': expected_ret}}
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


@pytest.mark.parametrize('payload', [
    {'error': {'status': 'TEST_KEY_SENTINEL', 'details': [{'reason': 'TEST_KEY_SENTINEL'}]}},
    {'error': {'status': 'PRIVATE\nBODY', 'details': [{'reason': 'PRIVATE PROMPT'}]}},
    {'error': {'status': {}, 'details': 'PRIVATE_BODY'}},
    [],
])
def test_untrusted_error_fields_not_logged(mock_google, caplog, payload):
    mock_google(lambda request: httpx.Response(403, json=payload))
    with caplog.at_level(logging.WARNING, logger=gemini_service.LOGGER_NAME):
        with pytest.raises(gemini_service.GeminiUpstreamError) as caught:
            asyncio.run(gemini_service.generate_text('system', 'prompt'))
    assert caught.value.status_code == 403
    assert caught.value.upstream_status is None
    assert caught.value.reason is None
    assert 'status_code=403 upstream_status=None reason=None' in caplog.text
    assert 'PRIVATE' not in caplog.text
    assert 'TEST_KEY_SENTINEL' not in caplog.text


def test_network_timeout_is_sanitized(mock_google, caplog):
    def handler(request):
        assert request.extensions['timeout']['read'] == 83
        raise httpx.ReadTimeout('TEST_KEY_SENTINEL PRIVATE_PROMPT', request=request)

    mock_google(handler)
    with caplog.at_level(logging.WARNING, logger=gemini_service.LOGGER_NAME):
        with pytest.raises(gemini_service.GeminiUpstreamError) as caught:
            asyncio.run(gemini_service.generate_text('system', 'prompt'))
    assert caught.value.status_code is None
    assert caught.value.upstream_status is None
    assert caught.value.reason == 'timeout'
    assert caught.value.__suppress_context__
    assert 'TEST_KEY_SENTINEL' not in caplog.text + str(caught.value)
    assert len([r for r in caplog.records if r.name == gemini_service.LOGGER_NAME]) == 1


def test_non_json_error_preserves_http_status(mock_google):
    mock_google(lambda request: httpx.Response(502, text='PRIVATE_BODY'))
    with pytest.raises(gemini_service.GeminiUpstreamError) as caught:
        asyncio.run(gemini_service.generate_text('system', 'prompt'))
    assert caught.value.status_code == 502
    assert caught.value.upstream_status is None
    assert caught.value.reason is None


def test_empty_candidates_has_safe_reason(mock_google):
    mock_google(lambda request: httpx.Response(200, json={'candidates': []}))
    with pytest.raises(gemini_service.GeminiUpstreamError) as caught:
        asyncio.run(gemini_service.generate_text('system', 'prompt'))
    assert caught.value.status_code == 200
    assert caught.value.reason == 'NO_USABLE_TEXT'


def test_prompt_feedback_block_returns_no_usable_text(mock_google, caplog):
    mock_google(lambda request: httpx.Response(200, json={
        'promptFeedback': {'blockReason': 'SAFETY'},
        'candidates': []
    }))
    with caplog.at_level(logging.WARNING, logger=gemini_service.LOGGER_NAME):
        with pytest.raises(gemini_service.GeminiUpstreamError) as caught:
            asyncio.run(gemini_service.generate_text('system', 'prompt'))
    assert caught.value.reason == 'NO_USABLE_TEXT'
    assert 'block_reason' in caplog.text
    assert 'SAFETY' in caplog.text


@pytest.mark.parametrize('payload', [
    None, [], {'candidates': 123}, {'candidates': 'malformed'},
    {'candidates': [None, {'content': None}]},
    {'candidates': [{'content': {'parts': [None, {'text': {}}]}}]},
    {'candidates': [{'content': {'parts': [{'text': 'thought_only', 'thought': True}]}}]},
])
def test_malformed_candidates_rejected_safely(mock_google, payload):
    mock_google(lambda request: httpx.Response(200, content=json.dumps(payload)))
    with pytest.raises(gemini_service.GeminiUpstreamError) as caught:
        asyncio.run(gemini_service.generate_text('system', 'prompt'))
    assert caught.value.reason == 'NO_USABLE_TEXT'


def test_non_json_success_rejected(mock_google):
    mock_google(lambda request: httpx.Response(200, text='PRIVATE_BODY'))
    with pytest.raises(gemini_service.GeminiUpstreamError) as caught:
        asyncio.run(gemini_service.generate_text('system', 'prompt'))
    assert caught.value.reason == 'NO_USABLE_TEXT'


def test_empty_system_prompt_omitted(mock_google):
    def handler(request):
        assert 'systemInstruction' not in json.loads(request.content)
        return httpx.Response(200, json={'candidates': [{'content': {'parts': [{'text': 'OK'}]}}]})

    mock_google(handler)
    assert asyncio.run(gemini_service.generate_text('', 'prompt')) == 'OK'
    assert asyncio.run(gemini_service.generate_text('   ', 'prompt')) == 'OK'


def test_missing_key_does_not_create_client(monkeypatch):
    monkeypatch.setattr(gemini_service, 'get_settings', lambda: SimpleNamespace(GEMINI_API_KEY=None))

    def forbidden_client(**kwargs):
        pytest.fail('No HTTP client should be created without a key')

    monkeypatch.setattr(gemini_service.httpx, 'AsyncClient', forbidden_client)
    with pytest.raises(gemini_service.GeminiNotConfiguredError):
        asyncio.run(gemini_service.generate_text('system', 'prompt'))


def test_network_error_sanitized(mock_google, caplog):
    def handler(request):
        raise httpx.ConnectError('TEST_KEY_SENTINEL PRIVATE_BODY', request=request)

    mock_google(handler)
    with pytest.raises(gemini_service.GeminiUpstreamError) as caught:
        asyncio.run(gemini_service.generate_text('system', 'prompt'))
    assert caught.value.reason == 'network_error'
    assert 'TEST_KEY_SENTINEL' not in caplog.text + str(caught.value)
    assert len([r for r in caplog.records if r.name == gemini_service.LOGGER_NAME and r.levelno == logging.WARNING]) == 1


@pytest.mark.parametrize('requested,effective', [(64, 256), (300, 300), (512, 512)])
def test_minimum_output_budget(mock_google, requested, effective):
    def handler(request):
        assert json.loads(request.content)['generationConfig']['maxOutputTokens'] == effective
        return httpx.Response(200, json={'candidates': [{'content': {'parts': [{'text': 'OK'}]}}]})

    mock_google(handler)
    assert asyncio.run(gemini_service.generate_text('system', 'prompt', max_output_tokens=requested)) == 'OK'


def test_no_text_metadata_excludes_private_content(mock_google, caplog):
    mock_google(lambda request: httpx.Response(200, json={
        'candidates': [
            {
                'finishReason': 'STOP',
                'content': {
                    'parts': [{'text': 'PRIVATE_THOUGHT', 'thought': True}]
                }
            }
        ],
        'usageMetadata': {
            'promptTokenCount': 20,
            'candidatesTokenCount': 64,
            'thoughtsTokenCount': 64,
            'PRIVATE_PATIENT': 123,
            'totalTokenCount': 84,
        },
    }))
    with pytest.raises(gemini_service.GeminiUpstreamError):
        asyncio.run(gemini_service.generate_text('PRIVATE_PROMPT', 'PRIVATE_PATIENT'))
    records = [record for record in caplog.records if record.name == gemini_service.LOGGER_NAME]
    assert len(records) == 1
    metadata = json.loads(records[0].getMessage().split('metadata=', 1)[1])
    assert metadata == {
        'finish_reasons': ['STOP'],
        'part_kinds': ['thought'],
        'usage': {
            'promptTokenCount': 20,
            'candidatesTokenCount': 64,
            'thoughtsTokenCount': 64,
            'totalTokenCount': 84,
        }
    }
    for secret in ('PRIVATE_PATIENT', 'PRIVATE_PROMPT', 'TEST_KEY_SENTINEL'):
        assert secret not in caplog.text


# --- Retry Policy Tests ---

def test_retry_503_then_200_returns_text_in_two_calls(mock_google, instant_sleep):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(503, json={'error': {'code': 503, 'status': 'UNAVAILABLE'}})
        return httpx.Response(200, json={'candidates': [{'content': {'parts': [{'text': 'Recovered after retry'}]}}]})

    mock_google(handler)
    result = asyncio.run(gemini_service.generate_text('system', 'prompt'))
    assert result == 'Recovered after retry'
    assert len(calls) == 2
    assert instant_sleep.call_count == 1


def test_persistent_503_makes_max_attempts_and_emits_one_warning(mock_google, instant_sleep, caplog):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(503, json={'error': {'code': 503, 'status': 'UNAVAILABLE', 'message': 'Overloaded'}})

    mock_google(handler)
    with caplog.at_level(logging.WARNING, logger=gemini_service.LOGGER_NAME):
        with pytest.raises(gemini_service.GeminiUpstreamError) as exc_info:
            asyncio.run(gemini_service.generate_text('system', 'prompt'))

    assert len(calls) == 3
    assert exc_info.value.status_code == 503
    assert exc_info.value.attempts == 3
    assert exc_info.value.category == 'upstream_5xx'
    assert exc_info.value.retryable is True

    warning_records = [r for r in caplog.records if r.name == gemini_service.LOGGER_NAME and r.levelno == logging.WARNING]
    assert len(warning_records) == 1
    assert 'status_code=503' in warning_records[0].getMessage()


@pytest.mark.parametrize('status,category', [
    (403, 'auth_or_permission'),
    (404, 'model_not_found'),
])
def test_non_retryable_errors_make_single_call(mock_google, instant_sleep, status, category):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(status, json={'error': {'code': status, 'message': 'Denied'}})

    mock_google(handler)
    with pytest.raises(gemini_service.GeminiUpstreamError) as exc_info:
        asyncio.run(gemini_service.generate_text('system', 'prompt'))

    assert len(calls) == 1
    assert exc_info.value.status_code == status
    assert exc_info.value.category == category
    assert exc_info.value.retryable is False
    assert instant_sleep.call_count == 0


def test_no_usable_text_makes_single_call(mock_google, instant_sleep):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={'candidates': []})

    mock_google(handler)
    with pytest.raises(gemini_service.GeminiUpstreamError) as exc_info:
        asyncio.run(gemini_service.generate_text('system', 'prompt'))

    assert len(calls) == 1
    assert exc_info.value.reason == 'NO_USABLE_TEXT'
    assert exc_info.value.category == 'unusable_response'
    assert exc_info.value.retryable is False
    assert instant_sleep.call_count == 0


def test_retry_delays_bounded_by_cap(mock_google, monkeypatch, instant_sleep):
    monkeypatch.setattr(gemini_service, 'get_settings', lambda: SimpleNamespace(
        GEMINI_API_KEY='TEST_KEY', GEMINI_MODEL='test-model',
        GEMINI_CONNECT_TIMEOUT_SECONDS=5, GEMINI_READ_TIMEOUT_SECONDS=5,
        GEMINI_WRITE_TIMEOUT_SECONDS=5, GEMINI_POOL_TIMEOUT_SECONDS=5,
        GEMINI_THINKING_LEVEL='low', GEMINI_MIN_OUTPUT_TOKENS=256,
        GEMINI_MAX_ATTEMPTS=4, GEMINI_RETRY_BASE_DELAY_SECONDS=2.0,
        GEMINI_RETRY_MAX_DELAY_SECONDS=3.0))

    mock_google(lambda req: httpx.Response(429, json={'error': {'code': 429}}))

    with pytest.raises(gemini_service.GeminiUpstreamError):
        asyncio.run(gemini_service.generate_text('system', 'prompt'))

    assert instant_sleep.call_count == 3
    for call in instant_sleep.call_args_list:
        delay = call[0][0]
        assert delay <= 3.0, f'Delay {delay} exceeded max cap 3.0'


def test_settings_defaults_and_clamps():
    from api.config import Settings

    defaults = {name: field.default for name, field in Settings.model_fields.items()}
    assert defaults['GEMINI_MODEL'] == 'gemini-3.1-flash-lite'
    assert defaults['GEMINI_MAX_ATTEMPTS'] == 3
    assert defaults['GEMINI_RETRY_BASE_DELAY_SECONDS'] == 0.75
    assert defaults['GEMINI_RETRY_MAX_DELAY_SECONDS'] == 4.0

    # Test clamping
    s_clamp_high = Settings(GEMINI_MAX_ATTEMPTS=10)
    assert s_clamp_high.GEMINI_MAX_ATTEMPTS == 5

    s_clamp_low = Settings(GEMINI_MAX_ATTEMPTS=0)
    assert s_clamp_low.GEMINI_MAX_ATTEMPTS == 1

    s_clamp_neg = Settings(GEMINI_RETRY_BASE_DELAY_SECONDS=-5.0)
    assert s_clamp_neg.GEMINI_RETRY_BASE_DELAY_SECONDS == 0.0

    s_clamp_max_order = Settings(GEMINI_RETRY_BASE_DELAY_SECONDS=3.0, GEMINI_RETRY_MAX_DELAY_SECONDS=1.0)
    assert s_clamp_max_order.GEMINI_RETRY_MAX_DELAY_SECONDS >= 3.0
