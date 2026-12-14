"""  
SQLAlchemy database models for HealSense
"""
from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, ForeignKey, Enum as SQLEnum, JSON, UniqueConstraint
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime
import enum

Base = declarative_base()


class DeviceType(str, enum.Enum):
    """Device type classification"""
    IOT_HARDWARE = "iot_hardware"  # Dedicated IoT device (ESP32, Arduino)
    MOBILE_APP = "mobile_app"      # Phone sensors via mobile app
    WEARABLE = "wearable"          # Smartwatch (Apple Watch, Galaxy Watch)
    MANUAL = "manual"              # Manual entry


class BpSource(str, enum.Enum):
    """Blood Pressure measurement acquisition source"""
    MANUAL_ENTRY = "manual_entry"  # User or clinician manual entry
    BLE_CUFF = "ble_cuff"          # Bluetooth-enabled cuff GATT profile
    HARDWARE_UART = "hardware_uart" # OEM NIBP hardware module connected via UART
    NONE = "none"                  # No BP reading provided


class HealthStatus(str, enum.Enum):
    """Health status classification"""
    NORMAL = "normal"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertSeverity(str, enum.Enum):
    """Alert severity levels"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Patient(Base):
    """Patient model"""
    __tablename__ = "patients"
    
    id = Column(String, primary_key=True, index=True)
    first_name = Column(String, nullable=False)
    last_name = Column(String, nullable=False)
    age = Column(Integer, nullable=False)
    gender = Column(String, nullable=False)
    blood_type = Column(String, nullable=True)
    email = Column(String, unique=True, nullable=True, index=True)
    phone = Column(String, nullable=True)
    
    # Medical History Context
    diabetes = Column(String, default="unknown")  # "true", "false", "unknown"
    smoking_status = Column(String, default="unknown") # "non_smoker", "former_smoker", "current_smoker", "unknown"
    medications = Column(JSON, default=list)
    past_conditions = Column(JSON, default=list)
    emergency_contacts = Column(JSON, default=list, server_default='[]', nullable=False)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    vital_signs = relationship("VitalSigns", back_populates="patient", cascade="all, delete-orphan")
    alerts = relationship("Alert", back_populates="patient", cascade="all, delete-orphan")
    devices = relationship("Device", back_populates="patient")
    user = relationship("User", back_populates="patient", uselist=False)


class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    full_name = Column(String, nullable=False)
    patient_id = Column(String, ForeignKey("patients.id"), unique=True, nullable=True, index=True)
    is_email_verified = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    last_login_at = Column(DateTime, nullable=True)
    patient = relationship("Patient", back_populates="user")
    verification_tokens = relationship("EmailVerificationToken", back_populates="user", cascade="all, delete-orphan")


class EmailVerificationToken(Base):
    __tablename__ = "email_verification_tokens"
    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String, unique=True, index=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    user = relationship("User", back_populates="verification_tokens")


class VitalSigns(Base):
    """Vital signs model"""
    __tablename__ = "vital_signs"
    
    id = Column(String, primary_key=True, index=True)
    patient_id = Column(String, ForeignKey("patients.id"), nullable=False, index=True)
    device_id = Column(String, ForeignKey("devices.device_id"), nullable=True)
    
    # Vital measurements
    heart_rate = Column(Float, nullable=False)
    spo2 = Column(Float, nullable=False)
    temperature = Column(Float, nullable=False)
    systolic_bp = Column(Float, nullable=True)
    diastolic_bp = Column(Float, nullable=True)
    respiratory_rate = Column(Float, nullable=True)
    
    # Blood pressure source tracking & offline recovery metadata (NEW)
    bp_source = Column(SQLEnum(BpSource), default=BpSource.NONE, nullable=False)
    delayed_sync = Column(Boolean, default=False, nullable=False)
    data_origin = Column(String(20), default="device", nullable=False, index=True)
    
    # Data source tracking
    data_source = Column(SQLEnum(DeviceType), default=DeviceType.IOT_HARDWARE)
    sensor_accuracy = Column(Float, nullable=True)  # Confidence score 0-1
    
    # Phone-specific context
    activity_context = Column(String, nullable=True)  # "resting", "walking", "exercising"
    location_lat = Column(Float, nullable=True)  # GPS latitude
    location_lng = Column(Float, nullable=True)  # GPS longitude
    
    # Metadata
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    status = Column(SQLEnum(HealthStatus), default=HealthStatus.NORMAL)
    risk_score = Column(Float, nullable=True)
    
    # AI Metadata
    prediction_confidence = Column(Float, nullable=True)
    full_probability_distribution = Column(JSON, nullable=True)
    model_version = Column(String, nullable=True)
    
    # Relationships
    patient = relationship("Patient", back_populates="vital_signs")
    device = relationship("Device", back_populates="vital_readings")


class HourlyVitalAggregate(Base):
    """Completed hourly observations and predictions for the hourly LSTM."""
    __tablename__ = "hourly_vital_aggregates"
    __table_args__ = (
        UniqueConstraint("device_id", "hour_start", name="uq_hourly_vitals_device_hour"),
    )

    id = Column(String, primary_key=True, index=True)
    patient_id = Column(String, ForeignKey("patients.id"), nullable=False, index=True)
    device_id = Column(String, ForeignKey("devices.device_id"), nullable=False, index=True)
    hour_start = Column(DateTime, nullable=False, index=True)
    heart_rate = Column(Float, nullable=True)
    spo2 = Column(Float, nullable=True)
    temperature = Column(Float, nullable=True)
    systolic_bp = Column(Float, nullable=True)
    diastolic_bp = Column(Float, nullable=True)
    sample_count = Column(Integer, default=0, nullable=False)
    is_complete = Column(Boolean, default=False, nullable=False)
    prediction_result = Column(JSON, nullable=True)
    prediction_attempted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class Alert(Base):
    """Alert model"""
    __tablename__ = "alerts"
    
    id = Column(String, primary_key=True, index=True)
    patient_id = Column(String, ForeignKey("patients.id"), nullable=False, index=True)
    
    message = Column(String, nullable=False)
    severity = Column(SQLEnum(AlertSeverity), nullable=False)
    vital_type = Column(String, nullable=True)
    
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    acknowledged = Column(Boolean, default=False)
    acknowledged_at = Column(DateTime, nullable=True)
    dismissed = Column(Boolean, default=False)
    dismissed_at = Column(DateTime, nullable=True)
    
    # Relationships
    patient = relationship("Patient", back_populates="alerts")


class Device(Base):
    """IoT Device model (supports hardware devices and phone sensors)"""
    __tablename__ = "devices"
    
    device_id = Column(String, primary_key=True, index=True)
    patient_id = Column(String, ForeignKey("patients.id"), nullable=True, index=True)
    
    # Device type and metadata
    device_type = Column(SQLEnum(DeviceType), default=DeviceType.IOT_HARDWARE)
    phone_model = Column(String, nullable=True)  # "Samsung Galaxy S8+"
    phone_os = Column(String, nullable=True)     # "Android 11"
    sensor_capabilities = Column(JSON, nullable=True)  # ["heart_rate", "spo2"]
    
    # Device authentication credentials (NEW)
    api_key_hash = Column(String(128), nullable=True)
    
    # Connection status
    connected = Column(Boolean, default=False)
    battery_level = Column(Integer, nullable=True)
    signal_strength = Column(Integer, nullable=True)
    last_heartbeat = Column(DateTime, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    patient = relationship("Patient", back_populates="devices")
    vital_readings = relationship("VitalSigns", back_populates="device")


class Emergency(Base):
    """Emergency event model"""
    __tablename__ = "emergencies"
    
    id = Column(String, primary_key=True, index=True)
    patient_id = Column(String, ForeignKey("patients.id"), nullable=False, index=True)
    
    location = Column(String, nullable=True)
    notes = Column(String, nullable=True)
    status = Column(String, default="dispatched")
    
    triggered_at = Column(DateTime, default=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)
