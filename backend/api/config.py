"""
HealSense Backend API - Configuration Management
Handles environment variables and application settings
"""
from pathlib import Path
from functools import lru_cache
import os
from typing import Optional

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""

    model_config = SettingsConfigDict(
        env_file=ROOT_ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )
    
    # App Configuration
    PROJECT_NAME: str = "HealSense"
    ENV: str = Field(default="development", validation_alias=AliasChoices("ENV", "FLASK_ENV"))
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    HOST: str = "0.0.0.0"
    PORT: int = 5000
    DEVICE_ONLINE_WINDOW_SECONDS: int = 45
    ALLOW_SIMULATED_TELEMETRY: bool = False
    
    # Security
    SECRET_KEY: Optional[str] = None
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720
    FRONTEND_BASE_URL: str = "http://localhost:8080"
    EMAIL_VERIFICATION_TOKEN_EXPIRE_HOURS: int = 24
    AUTH_ENFORCEMENT_ENABLED: bool = False
    ALLOWED_ORIGINS: str = "*"
    
    # Database
    DATABASE_URL: str = "postgresql://user:password@localhost:5432/healsense"

    # Email / SMTP
    MAIL_SERVER: Optional[str] = None
    MAIL_PORT: int = 587
    MAIL_USE_TLS: bool = True
    MAIL_USERNAME: Optional[str] = None
    MAIL_PASSWORD: Optional[str] = None
    MAIL_DEFAULT_SENDER: Optional[str] = None
    EMAILJS_SERVICE_ID: Optional[str] = None
    EMAILJS_TEMPLATE_ID: Optional[str] = None
    EMAILJS_PUBLIC_KEY: Optional[str] = Field(default=None, validation_alias=AliasChoices("EMAILJS_PUBLIC_KEY", "EMAILJS_USER_ID"))
    EMAILJS_PRIVATE_KEY: Optional[str] = Field(default=None, validation_alias=AliasChoices("EMAILJS_PRIVATE_KEY", "EMAILJS_ACCESS_TOKEN"))
    EMAILJS_API_URL: str = "https://api.emailjs.com/api/v1.0/email/send"
    EMAILJS_TIMEOUT_SECONDS: float = 15
    
    # Cache/Queue
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: Optional[str] = None
    
    # MQTT (IoT Communication)
    MQTT_BROKER: str = "localhost"
    MQTT_PORT: int = 1883
    MQTT_TOPIC: str = "healsense/vitals"
    MQTT_USERNAME: Optional[str] = None
    MQTT_PASSWORD: Optional[str] = None
    
    # Firebase (Optional)
    FIREBASE_CREDENTIALS_PATH: Optional[str] = None

    # AI Engines (Optional)
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_MODEL: str = "gpt-4o-mini"
    GEMINI_API_KEY: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    )
    GEMINI_MODEL: str = "gemini-3.1-flash-lite"
    GEMINI_CONNECT_TIMEOUT_SECONDS: float = 10
    GEMINI_READ_TIMEOUT_SECONDS: float = 90
    GEMINI_WRITE_TIMEOUT_SECONDS: float = 30
    GEMINI_POOL_TIMEOUT_SECONDS: float = 10
    GEMINI_THINKING_LEVEL: str = "low"
    GEMINI_MIN_OUTPUT_TOKENS: int = 256
    GEMINI_MAX_ATTEMPTS: int = 3
    GEMINI_RETRY_BASE_DELAY_SECONDS: float = 0.75
    GEMINI_RETRY_MAX_DELAY_SECONDS: float = 4.0
    
    # ML Model Paths
    MODEL_VERSION: str = "v1.0.2"  # Must match scripts/train_model.py MODEL_VERSION
    LSTM_MODEL_PATH: str = f"../data/models/{MODEL_VERSION}/lstm_best.h5"
    SCALER_PATH: str = f"../data/models/{MODEL_VERSION}/scaler.pkl"
    ENCODER_PATH: str = f"../data/models/{MODEL_VERSION}/label_encoder.pkl"
    IMPUTER_PATH: str = f"../data/models/{MODEL_VERSION}/imputer.pkl"
    
    # Fusion Engine Hyperparameters
    DETERMINISTIC_WEIGHT: float = 0.6
    ML_WEIGHT: float = 0.4
    
    # Alert Thresholds
    HEART_RATE_MIN: int = 50
    HEART_RATE_MAX: int = 120
    SPO2_MIN: int = 92
    TEMP_MAX: float = 38.0
    SYSTOLIC_BP_MIN: int = 90
    SYSTOLIC_BP_MAX: int = 140
    
    # WhatsApp Business API (Optional)
    WHATSAPP_API_URL: Optional[str] = None
    WHATSAPP_API_TOKEN: Optional[str] = None
    WHATSAPP_TEMPLATE_ALERT: str = "health_alert"
    
    # Twilio SMS (Optional)
    TWILIO_ACCOUNT_SID: Optional[str] = None
    TWILIO_AUTH_TOKEN: Optional[str] = None
    TWILIO_FROM_NUMBER: Optional[str] = None
    
    # Logging
    LOG_LEVEL: str = "INFO"

    @field_validator("GEMINI_API_KEY", mode="before")
    @classmethod
    def _normalize_gemini_key(cls, v):
        if isinstance(v, str):
            v = v.strip()
            if not v:
                v = None
        if not v:
            google_key = os.environ.get("GOOGLE_API_KEY", "").strip()
            if google_key:
                return google_key
            return None
        return v


    @field_validator("GEMINI_MAX_ATTEMPTS", mode="before")
    @classmethod
    def _clamp_gemini_max_attempts(cls, v):
        try:
            val = int(v)
            return max(1, min(5, val))
        except (ValueError, TypeError):
            return 3

    @field_validator("GEMINI_RETRY_BASE_DELAY_SECONDS", mode="before")
    @classmethod
    def _clamp_gemini_base_delay(cls, v):
        try:
            val = float(v)
            return max(0.0, val)
        except (ValueError, TypeError):
            return 0.75

    @field_validator("GEMINI_RETRY_MAX_DELAY_SECONDS", mode="before")
    @classmethod
    def _clamp_gemini_max_delay(cls, v):
        try:
            val = float(v)
            return max(0.0, val)
        except (ValueError, TypeError):
            return 4.0

    @model_validator(mode="after")
    def _validate_gemini_retry_delays(self):
        if self.GEMINI_RETRY_MAX_DELAY_SECONDS < self.GEMINI_RETRY_BASE_DELAY_SECONDS:
            self.GEMINI_RETRY_MAX_DELAY_SECONDS = self.GEMINI_RETRY_BASE_DELAY_SECONDS
        return self
    def __init__(self, **values):
        super().__init__(**values)
        if not self.GEMINI_API_KEY:
            self._gemini_key_source = "none"
        elif "GOOGLE_API_KEY" in values and "GEMINI_API_KEY" not in values:
            self._gemini_key_source = "GOOGLE_API_KEY_ALIAS"
        elif "GEMINI_API_KEY" in values:
            self._gemini_key_source = "GEMINI_API_KEY"
        elif os.environ.get("GEMINI_API_KEY", "").strip():
            self._gemini_key_source = "GEMINI_API_KEY"
        elif os.environ.get("GOOGLE_API_KEY", "").strip():
            self._gemini_key_source = "GOOGLE_API_KEY_ALIAS"
        else:
            self._gemini_key_source = "GEMINI_API_KEY"

    @property
    def gemini_key_source(self) -> str:
        return getattr(self, "_gemini_key_source", None) or "none"


@lru_cache()
def get_settings() -> Settings:
    """
    Get cached settings instance.
    Uses lru_cache to avoid recreating settings on every call.
    """
    return Settings()
