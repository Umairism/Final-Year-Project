from pathlib import Path

# HealSense access-control patch #3:
# - require a configured device API-key hash for external ESP32 telemetry
# - compare hashes in constant time
# - require the authenticated device to be assigned to the payload patient
# - split the owner-authenticated patient-vitals route onto a trusted
#   internal ingestion method instead of passing a stored hash as a key

service_path = Path("backend/api/services/telemetry_service.py")
patients_path = Path("backend/api/routes/patients.py")

for path in (service_path, patients_path):
    if not path.is_file():
        raise SystemExit(f"STOP: Missing expected file: {path}")


def replace(source: str, old: str, new: str, label: str) -> str:
    if old not in source:
        raise SystemExit(f"STOP: Expected code not found for {label}. No changes made.")
    return source.replace(old, new, 1)


# ---------------------------------------------------------------------------
# telemetry_service.py
# ---------------------------------------------------------------------------
service = service_path.read_text()
if "process_internal_telemetry" in service or "_process_validated_telemetry" in service:
    raise SystemExit("STOP: Telemetry split patch already appears applied. No changes made.")

service = replace(
    service,
    """import uuid
import logging
import hashlib
""",
    """import uuid
import logging
import hashlib
import hmac
""",
    "telemetry hmac import",
)

service = replace(
    service,
    """        # Check API key hash match if device has a configured key
        if device.api_key_hash:
            key_hash = hash_api_key(x_device_api_key)
            if key_hash != device.api_key_hash:
                logger.warning(f"Telemetry submission rejected: Invalid API key hash for device {device_id}")
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid X-Device-API-Key"
                )
""",
    """        # External hardware must have a provisioned API key. A missing
        # stored hash is a provisioning failure, never a bypass.
        if not device.api_key_hash:
            logger.warning(f"Telemetry submission rejected: No API key configured for device {device_id}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid device credentials or unregistered device"
            )

        if not hmac.compare_digest(hash_api_key(x_device_api_key), device.api_key_hash):
            logger.warning(f"Telemetry submission rejected: Invalid API key hash for device {device_id}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid X-Device-API-Key"
            )
""",
    "strict external device API-key check",
)

process_start_marker = "    async def process_telemetry("
validated_start_marker = """        timestamp = payload.timestamp or datetime.utcnow()
        device.connected = True
        device.last_heartbeat = datetime.utcnow()
"""
if process_start_marker not in service or validated_start_marker not in service:
    raise SystemExit("STOP: process_telemetry split markers not found. No changes made.")

process_start = service.index(process_start_marker)
validated_start = service.index(validated_start_marker, process_start)
validated_header_end = validated_start + len(validated_start_marker)

new_process_methods = '''    def _get_patient_or_404(self, patient_id: str, device_id: str, db: Session) -> Patient:
        patient = db.query(Patient).filter(Patient.id == patient_id).first()
        if not patient:
            logger.error(f"Telemetry ingestion failed: Patient {patient_id} not found for device {device_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Patient {patient_id} not found"
            )
        return patient

    async def process_telemetry(
        self,
        payload: TelemetryPayload,
        x_device_api_key: Optional[str],
        db: Session
    ) -> TelemetryResponse:
        """Process external ESP32 telemetry after strict device authentication."""
        device = self.authenticate_device(payload.device_id, x_device_api_key, db)
        patient = self._get_patient_or_404(payload.patient_id, payload.device_id, db)

        if device.patient_id != payload.patient_id:
            logger.warning(
                "Telemetry submission rejected: Device %s is not assigned to patient %s",
                payload.device_id,
                payload.patient_id,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid device credentials or unregistered device"
            )

        return await self._process_validated_telemetry(payload, device, patient, db)

    async def process_internal_telemetry(
        self,
        payload: TelemetryPayload,
        db: Session,
        *,
        authorized_patient_id: str,
    ) -> TelemetryResponse:
        """Process telemetry from an already owner-authenticated patient route.

        This trusted internal path must only be called after the route has
        authenticated the user and verified ownership of the patient. It
        deliberately does not accept or compare a hardware API key.
        """
        if payload.patient_id != authorized_patient_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to submit telemetry for this patient"
            )

        patient = self._get_patient_or_404(payload.patient_id, payload.device_id, db)
        device = db.query(Device).filter(Device.device_id == payload.device_id).first()
        if not device:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Device not found"
            )

        if device.patient_id not in (None, authorized_patient_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Device is not assigned to this patient"
            )

        if not device.connected:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Device is currently disabled or disconnected"
            )

        if device.patient_id is None:
            device.patient_id = authorized_patient_id

        return await self._process_validated_telemetry(payload, device, patient, db)

    async def _process_validated_telemetry(
        self,
        payload: TelemetryPayload,
        device: Device,
        patient: Patient,
        db: Session
    ) -> TelemetryResponse:
        """Shared persistence/prediction/broadcast pipeline for validated telemetry."""
        timestamp = payload.timestamp or datetime.utcnow()
        device.connected = True
        device.last_heartbeat = datetime.utcnow()
'''

service = (
    service[:process_start]
    + new_process_methods
    + service[validated_header_end:]
)
compile(service, str(service_path), "exec")

# ---------------------------------------------------------------------------
# patients.py internal caller
# ---------------------------------------------------------------------------
patients = patients_path.read_text()
if "process_internal_telemetry" in patients:
    raise SystemExit("STOP: Patient internal telemetry patch already appears applied. No changes made.")

owner_route_marker = (
    '@router.post("/{patient_id}/vitals", response_model=VitalSignsSchema, '
    'status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_patient_owner)])'
)
if owner_route_marker not in patients:
    raise SystemExit(
        "STOP: Patient vitals route is not owner-protected, so the trusted "
        "internal telemetry path is unsafe. No changes made."
    )

patients = replace(
    patients,
    """    # Process ingestion via shared telemetry service (bypassing hardware API key for internal patient route)
    telemetry_resp = await telemetry_service.process_telemetry(
        payload=payload,
        x_device_api_key=device.api_key_hash, # Use stored hash or None to satisfy internal route
        db=db
    )""",
    """    # This route is JWT-authenticated and patient-owner checked, so use
    # the trusted internal pipeline. A stored API-key hash is not a key.
    telemetry_resp = await telemetry_service.process_internal_telemetry(
        payload=payload,
        db=db,
        authorized_patient_id=patient_id,
    )""",
    "patient internal telemetry caller",
)
compile(patients, str(patients_path), "exec")

# Write only after both transformed sources compile in memory.
service_path.write_text(service)
patients_path.write_text(patients)
print("Telemetry internal/external split patch applied and Python syntax validated.")
