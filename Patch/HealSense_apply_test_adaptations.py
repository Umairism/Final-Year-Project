from pathlib import Path

# HealSense test adaptation for production access-control backport.
# Updates existing tests to authenticate as the seeded own-patient user.
# It does not modify production code.

FILES = {
    "auth": Path("backend/tests/test_auth.py"),
    "profile": Path("backend/tests/test_patient_profile.py"),
    "emergency": Path("backend/tests/test_emergency.py"),
    "ai_chat": Path("backend/tests/test_ai_chat.py"),
    "assistant": Path("backend/tests/test_patient_assistant.py"),
    "gemini": Path("backend/tests/test_gemini_service.py"),
    "phase2": Path("backend/tests/test_phase2_telemetry.py"),
}

for path in FILES.values():
    if not path.is_file():
        raise SystemExit(f"STOP: Missing expected test file: {path}. Run from the worktree root.")


def replace(source: str, old: str, new: str, label: str) -> str:
    if old not in source:
        raise SystemExit(f"STOP: Expected code not found for {label}. No changes made.")
    return source.replace(old, new, 1)


sources = {name: path.read_text() for name, path in FILES.items()}
if any("test-security-backport" in text or "profile-test-user" in text for text in sources.values()):
    raise SystemExit("STOP: Test adaptations already appear applied. No changes made.")

# ---------------------------------------------------------------------------
# test_auth.py: demo profile now requires the demo user's own token.
# ---------------------------------------------------------------------------
auth = sources["auth"]
auth = replace(
    auth,
    """def test_demo_user_is_idempotent_and_enforcement_off():""",
    """def test_demo_user_is_idempotent_and_profile_requires_own_token():""",
    "auth demo test name",
)
auth = replace(
    auth,
    """    assert client.post("/api/v1/auth/login",json={"email":"umair@healsense.com","password":"password123"}).status_code == 200
    assert client.get("/api/v1/patients/P001/profile").status_code == 200""",
    """    login=client.post("/api/v1/auth/login",json={"email":"umair@healsense.com","password":"password123"}); assert login.status_code == 200
    assert client.get("/api/v1/patients/P001/profile").status_code == 401
    assert client.get("/api/v1/patients/P001/profile",headers={"Authorization":"Bearer "+login.json()["access_token"]}).status_code == 200""",
    "auth demo profile token assertions",
)
sources["auth"] = auth

# ---------------------------------------------------------------------------
# test_patient_profile.py: authenticate as PROFILE's own linked user.
# ---------------------------------------------------------------------------
profile = sources["profile"]
profile = replace(
    profile,
    """import importlib.util
from pathlib import Path
""",
    """import importlib.util
from pathlib import Path
from types import SimpleNamespace
""",
    "profile SimpleNamespace import",
)
profile = replace(
    profile,
    """from api.app import app
from api.models.database import Base, get_db""",
    """from api.app import app
from api.models.database import Base, get_db
from api.routes.auth import get_current_user""",
    "profile auth import",
)
profile = replace(
    profile,
    """    app.dependency_overrides[get_db] = lambda: db
    try:""",
    """    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id='profile-test-user', email='profile@example.com', patient_id='PROFILE',
        is_active=True, is_email_verified=True)
    try:""",
    "profile authenticated fixture",
)
profile = replace(
    profile,
    """def test_unknown_profile_is_404(profile_db, method, path, payload):
    response = TestClient(app).request(method, path, **({'json': payload} if payload else {}))
    assert response.status_code == 404""",
    """def test_other_or_unknown_profile_is_forbidden_for_profile_user(profile_db, method, path, payload):
    response = TestClient(app).request(method, path, **({'json': payload} if payload else {}))
    assert response.status_code == 403""",
    "profile forbidden expectation",
)
sources["profile"] = profile

# ---------------------------------------------------------------------------
# test_emergency.py: authenticate as P001's own linked user on every test.
# ---------------------------------------------------------------------------
emergency = sources["emergency"]
emergency = replace(
    emergency,
    """from fastapi.testclient import TestClient
from api.app import app
from api.models.database import get_db""",
    """from types import SimpleNamespace

from fastapi.testclient import TestClient
from api.app import app
from api.models.database import get_db
from api.routes.auth import get_current_user""",
    "emergency auth imports",
)
emergency = replace(
    emergency,
    """def clear_override():
    app.dependency_overrides[get_db]=override
    yield""",
    """def clear_override():
    app.dependency_overrides[get_db]=override
    app.dependency_overrides[get_current_user]=lambda: SimpleNamespace(id='emergency-test-user',email='emergency@example.com',patient_id='P001',is_active=True,is_email_verified=True)
    yield""",
    "emergency per-test auth override",
)
emergency = replace(
    emergency,
    """def test_emergency_missing_patient():
    setup(); assert client.post('/api/v1/patients/MISSING/emergency').status_code==404""",
    """def test_emergency_other_or_missing_patient_forbidden():
    setup(); assert client.post('/api/v1/patients/MISSING/emergency').status_code==403""",
    "emergency forbidden expectation",
)
sources["emergency"] = emergency

# ---------------------------------------------------------------------------
# test_ai_chat.py: generic AI chat now requires any verified user.
# ---------------------------------------------------------------------------
ai_chat = sources["ai_chat"]
ai_chat = replace(
    ai_chat,
    """from types import SimpleNamespace

from fastapi.testclient import TestClient

from api.app import app
from api.routes import ai
from api.services import gemini_service""",
    """from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api.app import app
from api.routes import ai
from api.routes.auth import get_current_user
from api.services import gemini_service


@pytest.fixture(autouse=True)
def authenticated_user():
    previous = dict(app.dependency_overrides)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id='ai-chat-test-user', email='ai-chat@example.com', patient_id='PA-TEST',
        is_active=True, is_email_verified=True)
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)""",
    "ai chat authenticated fixture",
)
sources["ai_chat"] = ai_chat

# ---------------------------------------------------------------------------
# test_patient_assistant.py: authenticate as PA1's own linked user.
# ---------------------------------------------------------------------------
assistant = sources["assistant"]
assistant = replace(
    assistant,
    """from api.routes import ai
from api.services import fusion_engine, gemini_service, patient_assistant""",
    """from api.routes import ai
from api.routes.auth import get_current_user
from api.services import fusion_engine, gemini_service, patient_assistant""",
    "assistant auth import",
)
assistant = replace(
    assistant,
    """    app.dependency_overrides[get_db] = lambda: session
    try:""",
    """    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id='assistant-test-user', email='assistant@example.com', patient_id='PA1',
        is_active=True, is_email_verified=True)
    try:""",
    "assistant authenticated fixture",
)
sources["assistant"] = assistant

# ---------------------------------------------------------------------------
# test_gemini_service.py: mocked assistant route also needs its user.
# ---------------------------------------------------------------------------
gemini = sources["gemini"]
gemini = replace(
    gemini,
    """from api.routes import ai
from api.services import gemini_service""",
    """from api.routes import ai
from api.routes.auth import get_current_user
from api.services import gemini_service""",
    "gemini auth import",
)
gemini = replace(
    gemini,
    """    app.dependency_overrides[get_db] = lambda: database
    monkeypatch.setattr(ai, 'build_patient_context', lambda *args: {'available': True})""",
    """    app.dependency_overrides[get_db] = lambda: database
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id='gemini-test-user', email='gemini@example.com', patient_id='mock',
        is_active=True, is_email_verified=True)
    monkeypatch.setattr(ai, 'build_patient_context', lambda *args: {'available': True})""",
    "gemini assistant auth override",
)
sources["gemini"] = gemini

# ---------------------------------------------------------------------------
# test_phase2_telemetry.py: add strict key-hash and assignment coverage.
# ---------------------------------------------------------------------------
phase2 = sources["phase2"]
phase2 = replace(
    phase2,
    """    db.add(disabled_device)

    db.commit()""",
    """    db.add(disabled_device)

    # Seed another patient and a connected device with no configured key.
    other_patient = Patient(
        id="p_other",
        first_name="Jane",
        last_name="Roe",
        age=52,
        gender="female",
        diabetes="false",
        smoking_status="non_smoker"
    )
    db.add(other_patient)

    nohash_device = Device(
        device_id="ESP32_NOHASH_003",
        patient_id="p_12345",
        device_type=DeviceType.IOT_HARDWARE,
        connected=True,
        api_key_hash=None
    )
    db.add(nohash_device)

    db.commit()""",
    "phase2 strict telemetry seeds",
)
phase2 = replace(
    phase2,
    """# --- 2. Payload & Validation Tests ---""",
    """def test_telemetry_device_without_configured_key_rejected():
    \"\"\"A null stored hash must never accept an arbitrary supplied key.\"\"\"
    payload = {
        "device_id": "ESP32_NOHASH_003",
        "patient_id": "p_12345",
        "heart_rate": 78.0,
        "spo2": 98.0,
        "temperature": 36.8
    }
    headers = {"X-Device-API-Key": "any_key_at_all"}
    response = client.post("/api/v1/telemetry", json=payload, headers=headers)
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid device credentials or unregistered device"

    db = TestingSessionLocal()
    assert db.query(VitalSigns).filter(VitalSigns.device_id == "ESP32_NOHASH_003").count() == 0
    db.close()


def test_telemetry_correct_key_wrong_patient_rejected():
    \"\"\"A valid device key cannot submit telemetry for another patient.\"\"\"
    payload = {
        "device_id": "ESP32_PATIENT_001",
        "patient_id": "p_other",
        "heart_rate": 78.0,
        "spo2": 98.0,
        "temperature": 36.8
    }
    headers = {"X-Device-API-Key": "secret_esp32_key_123"}
    response = client.post("/api/v1/telemetry", json=payload, headers=headers)
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid device credentials or unregistered device"

    db = TestingSessionLocal()
    assert db.query(VitalSigns).filter(VitalSigns.patient_id == "p_other").count() == 0
    db.close()


# --- 2. Payload & Validation Tests ---""",
    "phase2 strict telemetry tests",
)
sources["phase2"] = phase2

# Compile every transformed test module before writing anything.
for name, source in sources.items():
    compile(source, str(FILES[name]), "exec")

for name, source in sources.items():
    FILES[name].write_text(source)

print("Existing-test access-control adaptations applied and Python syntax validated.")
print("Files changed:")
for path in FILES.values():
    print(f"- {path}")
