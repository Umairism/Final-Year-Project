from datetime import datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.models.database.models import Base, Device, DeviceType, Patient, VitalSigns
from api.services.hourly_aggregation_service import HourlyAggregationService
from api.services.prediction_service import PredictionService


class IdentityScaler:
    def transform(self, values):
        return np.asarray(values, dtype=np.float32)


class RecordingPredictor:
    history_hours_required = 48
    sequence_length = 24

    def __init__(self):
        self.calls = []

    def predict_risk(self, history):
        self.calls.append(history)
        if len(history) < self.history_hours_required:
            return None
        return {"predicted_class": "normal", "probability": 0.8}


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_hourly_aggregation_creates_gaps_and_reprocesses_late_data():
    db = _session()
    try:
        start = datetime(2026, 1, 1)
        patient = Patient(
            id="patient-1",
            first_name="Test",
            last_name="Patient",
            age=30,
            gender="unspecified",
        )
        device = Device(
            device_id="device-1",
            patient_id=patient.id,
            device_type=DeviceType.IOT_HARDWARE,
            connected=True,
        )
        db.add_all([patient, device])
        db.flush()

        readings = [
            VitalSigns(
                id="reading-first",
                patient_id=patient.id,
                device_id=device.device_id,
                heart_rate=70,
                spo2=99,
                temperature=36.5,
                timestamp=start + timedelta(minutes=15),
            ),
            VitalSigns(
                id="reading-last-a",
                patient_id=patient.id,
                device_id=device.device_id,
                heart_rate=90,
                spo2=97,
                temperature=37.5,
                systolic_bp=125,
                diastolic_bp=82,
                timestamp=start + timedelta(hours=47, minutes=10),
            ),
            VitalSigns(
                id="reading-last-b",
                patient_id=patient.id,
                device_id=device.device_id,
                heart_rate=100,
                spo2=95,
                temperature=38.5,
                systolic_bp=130,
                diastolic_bp=85,
                timestamp=start + timedelta(hours=47, minutes=50),
            ),
        ]
        db.add_all(readings)
        db.flush()

        service = HourlyAggregationService()
        predictor = RecordingPredictor()
        through_time = start + timedelta(hours=48)
        result = service.process_completed_hours(
            db, device, patient.id, through_time, predictor
        )
        db.commit()

        assert result == {"predicted_class": "normal", "probability": 0.8}
        assert len(predictor.calls) == 1
        assert len(predictor.calls[0]) == 48
        assert predictor.calls[0][1] == {
            "heart_rate": None,
            "spo2": None,
            "temperature": None,
            "systolic_bp": None,
            "diastolic_bp": None,
        }
        assert predictor.calls[0][-1]["heart_rate"] == 95
        assert predictor.calls[0][-1]["systolic_bp"] == 130
        assert predictor.calls[0][-1]["diastolic_bp"] == 85

        service.process_completed_hours(db, device, patient.id, through_time, predictor)
        assert len(predictor.calls) == 1

        db.add(
            VitalSigns(
                id="reading-late",
                patient_id=patient.id,
                device_id=device.device_id,
                heart_rate=80,
                spo2=98,
                temperature=37,
                timestamp=start + timedelta(hours=46, minutes=30),
            )
        )
        db.flush()
        service.process_completed_hours(
            db,
            device,
            patient.id,
            through_time,
            predictor,
            changed_timestamp=start + timedelta(hours=46, minutes=30),
        )
        assert len(predictor.calls) == 2
        assert predictor.calls[-1][46]["heart_rate"] == 80
    finally:
        db.close()


def test_v12_input_uses_48_hour_ages_and_six_hour_forward_fill():
    service = object.__new__(PredictionService)
    service.model = None
    service.scaler = IdentityScaler()
    service.label_encoder = None
    service.sequence_length = 24
    service.history_hours_required = 48
    service.features = [
        "heart_rate",
        "spo2",
        "temperature",
        "systolic_bp",
        "diastolic_bp",
    ]
    service.include_missing_indicators = False
    service.include_age_channels = True
    service.ffill_limit = 6
    service.age_cap_hours = 24
    service.n_input_features = 10
    service.medians = {
        "heart_rate": 60,
        "spo2": 98,
        "temperature": 37,
        "systolic_bp": 120,
        "diastolic_bp": 80,
    }

    history = [
        {
            "heart_rate": 70 if hour == 20 else None,
            "spo2": 98,
            "temperature": 37,
            "systolic_bp": 120,
            "diastolic_bp": None,
        }
        for hour in range(48)
    ]
    result = service._build_age_channel_input(history)

    assert result.shape == (1, 24, 10)
    assert result[0, 0, 0] == 70
    assert result[0, 0, 5] == np.float32(4 / 24)
    assert result[0, 2, 0] == 70
    assert result[0, 2, 5] == np.float32(6 / 24)
    assert result[0, 3, 0] == 60
    assert result[0, 3, 5] == np.float32(7 / 24)
    assert np.all(result[0, :, 9] == 1)


def test_v12_prediction_applies_class_scale_before_argmax():
    class Model:
        def predict(self, sequence, verbose=0):
            assert sequence.shape == (1, 24, 10)
            return np.asarray([[0.4, 0.6]], dtype=np.float32)

    class LabelEncoder:
        def inverse_transform(self, values):
            return np.asarray(["low", "high"])[values]

    service = object.__new__(PredictionService)
    service.model = Model()
    service.scaler = IdentityScaler()
    service.label_encoder = LabelEncoder()
    service.settings = SimpleNamespace(MODEL_VERSION="v1.2.0")
    service.imputation_source = "training_median_artifact"
    service.sequence_length = 24
    service.history_hours_required = 48
    service.features = [
        "heart_rate",
        "spo2",
        "temperature",
        "systolic_bp",
        "diastolic_bp",
    ]
    service.include_missing_indicators = False
    service.include_age_channels = True
    service.ffill_limit = 6
    service.age_cap_hours = 24
    service.class_scale = np.asarray([2, 1], dtype=np.float32)
    service.n_input_features = 10
    service.medians = {
        "heart_rate": 60,
        "spo2": 98,
        "temperature": 37,
        "systolic_bp": 120,
        "diastolic_bp": 80,
    }
    history = [
        {
            "heart_rate": 70,
            "spo2": 98,
            "temperature": 37,
            "systolic_bp": 120,
            "diastolic_bp": 80,
        }
        for _ in range(48)
    ]

    assert service.predict_risk(history[:47]) is None
    result = service.predict_risk(history)

    assert result["predicted_class"] == "low"
    assert result["probability"] == pytest.approx(0.4)
    assert result["full_probability_distribution"]["high"] == pytest.approx(0.6)
