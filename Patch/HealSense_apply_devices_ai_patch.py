from pathlib import Path

# HealSense access-control patch #2:
# - authenticate and owner-scope device management routes
# - add an owner-authenticated hardware API-key provisioning/rotation route
# - authenticate AI routes and owner-scope patient-assistant
# - disable legacy orphan-patient creation (registration creates Patient+User)

devices_path = Path("backend/api/routes/devices.py")
ai_path = Path("backend/api/routes/ai.py")
patients_path = Path("backend/api/routes/patients.py")

for path in (devices_path, ai_path, patients_path):
    if not path.is_file():
        raise SystemExit(f"STOP: Missing expected file: {path}")


def replace(source: str, old: str, new: str, label: str) -> str:
    if old not in source:
        raise SystemExit(f"STOP: Expected code not found for {label}. No changes made.")
    return source.replace(old, new, 1)


# ---------------------------------------------------------------------------
# devices.py
# ---------------------------------------------------------------------------
devices = devices_path.read_text()
if "issue_device_api_key" in devices or "_get_owned_device" in devices:
    raise SystemExit("STOP: Device access patch already appears applied. No changes made.")

devices = replace(
    devices,
    """from fastapi import APIRouter, HTTPException, status, Depends
from sqlalchemy.orm import Session
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel

from api.models.schemas import DeviceStatus
from api.models.database import Device, DeviceType, get_db
from api.services.realtime import realtime_manager""",
    """import secrets

from fastapi import APIRouter, HTTPException, status, Depends
from sqlalchemy.orm import Session
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel

from api.models.schemas import DeviceStatus
from api.models.database import Device, DeviceType, Patient, User, get_db
from api.routes.auth import get_current_user
from api.services.realtime import realtime_manager
from api.services.telemetry_service import hash_api_key""",
    "devices imports",
)

devices = replace(
    devices,
    """router = APIRouter()
""",
    '''router = APIRouter()


def _device_not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Device not found",
    )


def _own_patient_id(current_user: User) -> str:
    if not current_user.patient_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "patient_not_linked",
                "message": "This account is not linked to a patient record",
            },
        )
    return current_user.patient_id


def _require_own_patient(current_user: User, patient_id: str) -> str:
    own_patient_id = _own_patient_id(current_user)
    if patient_id != own_patient_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this patient's devices",
        )
    return own_patient_id


def _get_owned_device(db: Session, device_id: str, current_user: User) -> Device:
    own_patient_id = _own_patient_id(current_user)
    device = (
        db.query(Device)
        .filter(Device.device_id == device_id, Device.patient_id == own_patient_id)
        .first()
    )
    if not device:
        raise _device_not_found()
    return device


def _get_assignable_device(db: Session, device_id: str, current_user: User):
    own_patient_id = _own_patient_id(current_user)
    patient = db.query(Patient).filter(Patient.id == own_patient_id).first()
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Linked patient not found",
        )
    device = db.query(Device).filter(Device.device_id == device_id).first()
    if device and device.patient_id not in (None, own_patient_id):
        raise _device_not_found()
    return device, own_patient_id


def _device_summary(device: Device):
    return {
        "device_id": device.device_id,
        "patient_id": device.patient_id,
        "device_type": device.device_type.value if device.device_type else None,
        "connected": device.connected,
        "battery_level": device.battery_level,
        "signal_strength": device.signal_strength,
        "last_heartbeat": device.last_heartbeat,
    }

''',
    "devices helpers",
)

devices = replace(
    devices,
    """@router.get("/{device_id}/status", response_model=DeviceStatus)
async def get_device_status(device_id: str, db: Session = Depends(get_db)):
    \"\"\"Get device status\"\"\"
    device = db.query(Device).filter(Device.device_id == device_id).first()

    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device {device_id} not found"
        )
    """,
    """@router.get("/{device_id}/status", response_model=DeviceStatus)
async def get_device_status(
    device_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    \"\"\"Get status for a device assigned to the authenticated user.\"\"\"
    device = _get_owned_device(db, device_id, current_user)
    """,
    "device status auth",
)

devices = replace(
    devices,
    """@router.post("/{device_id}/connect")
async def connect_device(device_id: str, patient_id: str, db: Session = Depends(get_db)):
    \"\"\"Connect device to a patient\"\"\"
    device = db.query(Device).filter(Device.device_id == device_id).first()
    """,
    """@router.post("/{device_id}/connect")
async def connect_device(
    device_id: str,
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    \"\"\"Connect a device to the authenticated user's own patient.\"\"\"
    _require_own_patient(current_user, patient_id)
    device, _ = _get_assignable_device(db, device_id, current_user)
    """,
    "device connect auth",
)

devices = replace(
    devices,
    """@router.post("/{device_id}/disconnect")
async def disconnect_device(device_id: str, db: Session = Depends(get_db)):
    \"\"\"Disconnect device\"\"\"
    device = db.query(Device).filter(Device.device_id == device_id).first()

    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device {device_id} not found"
        )
    """,
    """@router.post("/{device_id}/disconnect")
async def disconnect_device(
    device_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    \"\"\"Disconnect a device assigned to the authenticated user.\"\"\"
    device = _get_owned_device(db, device_id, current_user)
    """,
    "device disconnect auth",
)

if devices.count('"device": device') != 2:
    raise SystemExit("STOP: Expected exactly two raw device responses. No changes made.")
devices = devices.replace('"device": device', '"device": _device_summary(device)')

api_key_endpoint = '''

@router.post("/{device_id}/api-key")
async def issue_device_api_key(
    device_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Provision or rotate a hardware device API key.

    The raw key is returned only in this response. Only its SHA-256 hash
    is stored in the database.
    """
    device, own_patient_id = _get_assignable_device(db, device_id, current_user)

    if device and device.device_type != DeviceType.IOT_HARDWARE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="API keys can only be issued to IoT hardware devices",
        )

    if not device:
        device = Device(
            device_id=device_id,
            patient_id=own_patient_id,
            device_type=DeviceType.IOT_HARDWARE,
            connected=True,
        )
        db.add(device)

    raw_api_key = secrets.token_urlsafe(32)
    device.patient_id = own_patient_id
    device.api_key_hash = hash_api_key(raw_api_key)
    device.connected = True
    device.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(device)

    return {
        "message": "Device API key issued. Store it now; it will not be shown again.",
        "device_id": device.device_id,
        "patient_id": device.patient_id,
        "device_api_key": raw_api_key,
    }

'''
devices = replace(
    devices,
    '\n@router.post("/register/phone")',
    api_key_endpoint + '\n@router.post("/register/phone")',
    "device api-key endpoint",
)

devices = replace(
    devices,
    """async def register_phone_device(
    data: PhoneDeviceRegister,
    db: Session = Depends(get_db)
):""",
    """async def register_phone_device(
    data: PhoneDeviceRegister,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):""",
    "phone registration auth signature",
)

devices = replace(
    devices,
    """    # Generate unique device ID for phone
    device_id = f"PHONE_{data.patient_id}\"""",
    """    _require_own_patient(current_user, data.patient_id)
    patient = db.query(Patient).filter(Patient.id == data.patient_id).first()
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Linked patient not found",
        )

    # Generate unique device ID for phone
    device_id = f"PHONE_{data.patient_id}\"""",
    "phone registration owner check",
)

devices = replace(
    devices,
    """    if existing:
        # Update existing phone device
        existing.device_type = DeviceType.MOBILE_APP""",
    """    if existing:
        if existing.patient_id not in (None, data.patient_id):
            raise _device_not_found()
        # Update existing phone device
        existing.patient_id = data.patient_id
        existing.device_type = DeviceType.MOBILE_APP""",
    "phone existing ownership",
)

devices = replace(
    devices,
    """@router.get("/patient/{patient_id}/sources")
async def get_patient_data_sources(patient_id: str, db: Session = Depends(get_db)):""",
    """@router.get("/patient/{patient_id}/sources")
async def get_patient_data_sources(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):""",
    "patient sources auth signature",
)

devices = replace(
    devices,
    """    devices = db.query(Device).filter(
        Device.patient_id == patient_id
    ).order_by(""",
    """    _require_own_patient(current_user, patient_id)
    devices = db.query(Device).filter(
        Device.patient_id == patient_id
    ).order_by(""",
    "patient sources owner check",
)
compile(devices, str(devices_path), "exec")

# ---------------------------------------------------------------------------
# ai.py
# ---------------------------------------------------------------------------
ai = ai_path.read_text()
if "get_current_user" in ai:
    raise SystemExit("STOP: AI access patch already appears applied. No changes made.")

ai = replace(
    ai,
    "from api.models.database import get_db, Patient",
    "from api.models.database import get_db, Patient, User\nfrom api.routes.auth import get_current_user",
    "ai imports",
)
ai = replace(
    ai,
    """@router.get("/providers")
async def ai_providers_status():""",
    """@router.get("/providers")
async def ai_providers_status(current_user: User = Depends(get_current_user)):""",
    "ai providers auth",
)
ai = replace(
    ai,
    """@router.post("/chat", response_model=ChatResponse)
async def ai_chat(payload: ChatRequest):""",
    """@router.post("/chat", response_model=ChatResponse)
async def ai_chat(payload: ChatRequest, current_user: User = Depends(get_current_user)):""",
    "ai chat auth",
)
ai = replace(
    ai,
    """async def patient_assistant(payload: PatientAssistantRequest, db: Session = Depends(get_db)):
    patient = db.query(Patient).filter(Patient.id == payload.patient_id).first()""",
    """async def patient_assistant(
    payload: PatientAssistantRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    patient = (
        db.query(Patient)
        .filter(
            Patient.id == payload.patient_id,
            Patient.id == current_user.patient_id,
        )
        .first()
    )""",
    "patient assistant owner check",
)
compile(ai, str(ai_path), "exec")

# ---------------------------------------------------------------------------
# patients.py legacy create endpoint
# ---------------------------------------------------------------------------
patients = patients_path.read_text()
if "patient_creation_via_registration" in patients:
    raise SystemExit("STOP: Patient-create patch already appears applied. No changes made.")

if "from api.routes.auth import get_current_user" not in patients:
    patients = replace(
        patients,
        "from api.models.database import (",
        "from api.routes.auth import get_current_user\nfrom api.models.database import (",
        "patients auth import",
    )

create_marker = '@router.post("/", response_model=PatientSchema, status_code=status.HTTP_201_CREATED)'
next_marker = '@router.put("/{patient_id}", response_model=PatientSchema'
if create_marker not in patients or next_marker not in patients:
    raise SystemExit("STOP: Patient create/put route markers not found. No changes made.")
start = patients.index(create_marker)
end = patients.index(next_marker, start)
create_replacement = '''@router.post(
    "/",
    response_model=PatientSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_user)],
)
async def create_patient(patient: PatientCreate, db: Session = Depends(get_db)):
    """Legacy orphan-patient creation is disabled.

    Registration is the supported path because it atomically creates the
    verified user account and its linked patient record.
    """
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "error": "patient_creation_via_registration",
            "message": "Create patient accounts through /auth/register",
        },
    )


'''
patients = patients[:start] + create_replacement + patients[end:]
compile(patients, str(patients_path), "exec")

# Write only after every source has been computed and compiled in memory.
devices_path.write_text(devices)
ai_path.write_text(ai)
patients_path.write_text(patients)
print("Device/AI/patient-create access patch applied and Python syntax validated.")
