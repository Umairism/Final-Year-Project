"""Build completed hourly LSTM inputs from raw vital-sign telemetry."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from api.models.database import Device, HourlyVitalAggregate, VitalSigns
from api.models.database.models import DeviceType

logger = logging.getLogger(__name__)

_VALUE_FIELDS = (
    "heart_rate",
    "spo2",
    "temperature",
    "systolic_bp",
    "diastolic_bp",
)


def _utc_naive(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _hour_start(value: datetime) -> datetime:
    value = _utc_naive(value)
    return value.replace(minute=0, second=0, microsecond=0)


class HourlyAggregationService:
    """Persist completed hourly buckets and cache their latest model result."""

    def process_completed_hours(
        self,
        db: Session,
        device: Device,
        patient_id: str,
        through_time: datetime,
        predictor: Any,
        changed_timestamp: Optional[datetime] = None,
    ) -> Optional[Dict[str, Any]]:
        if device.device_type != DeviceType.IOT_HARDWARE:
            return None

        required_hours = max(
            int(predictor.history_hours_required),
            int(predictor.sequence_length),
        )
        completed_before = _hour_start(through_time)
        expected_latest_hour = completed_before - timedelta(hours=1)
        latest_aggregate = (
            db.query(HourlyVitalAggregate)
            .filter(HourlyVitalAggregate.device_id == device.device_id)
            .order_by(HourlyVitalAggregate.hour_start.desc())
            .first()
        )
        changed_hour = _hour_start(changed_timestamp) if changed_timestamp else None
        change_is_in_model_window = (
            changed_hour is not None
            and changed_hour < completed_before
            and changed_hour >= completed_before - timedelta(hours=required_hours)
        )
        if (
            latest_aggregate
            and latest_aggregate.patient_id == patient_id
            and latest_aggregate.is_complete
            and latest_aggregate.hour_start == expected_latest_hour
            and not change_is_in_model_window
        ):
            return latest_aggregate.prediction_result

        first_timestamp = (
            db.query(VitalSigns.timestamp)
            .filter(
                VitalSigns.patient_id == patient_id,
                VitalSigns.device_id == device.device_id,
            )
            .order_by(VitalSigns.timestamp.asc())
            .first()
        )
        if not first_timestamp:
            return None

        first_hour = _hour_start(first_timestamp[0])
        window_start = max(
            first_hour,
            completed_before - timedelta(hours=required_hours),
        )
        if window_start >= completed_before:
            return None

        if change_is_in_model_window:
            recompute_start = max(window_start, changed_hour)
        elif latest_aggregate:
            recompute_start = max(
                window_start,
                latest_aggregate.hour_start + timedelta(hours=1),
            )
        else:
            recompute_start = window_start

        raw_rows = (
            db.query(VitalSigns)
            .filter(
                VitalSigns.patient_id == patient_id,
                VitalSigns.device_id == device.device_id,
                VitalSigns.timestamp >= recompute_start,
                VitalSigns.timestamp < completed_before,
            )
            .order_by(VitalSigns.timestamp.asc(), VitalSigns.id.asc())
            .all()
        )

        rows_by_hour: Dict[datetime, List[VitalSigns]] = {}
        for row in raw_rows:
            rows_by_hour.setdefault(_hour_start(row.timestamp), []).append(row)

        existing_aggregates = (
            db.query(HourlyVitalAggregate)
            .filter(
                HourlyVitalAggregate.device_id == device.device_id,
                HourlyVitalAggregate.hour_start >= window_start,
                HourlyVitalAggregate.hour_start < completed_before,
            )
            .all()
        )
        aggregates_by_hour = {
            aggregate.hour_start: aggregate
            for aggregate in existing_aggregates
        }

        aggregates: List[HourlyVitalAggregate] = []
        history_changed = False
        hour = window_start
        while hour < completed_before:
            aggregate = aggregates_by_hour.get(hour)
            if (
                hour < recompute_start
                and aggregate is not None
                and aggregate.is_complete
            ):
                aggregates.append(aggregate)
                hour += timedelta(hours=1)
                continue

            hour_rows = rows_by_hour.get(hour, [])
            values = self._aggregate_values(hour_rows)
            if aggregate is None:
                aggregate = HourlyVitalAggregate(
                    id=str(uuid.uuid4()),
                    patient_id=patient_id,
                    device_id=device.device_id,
                    hour_start=hour,
                    **values,
                )
                db.add(aggregate)
                history_changed = True
            else:
                if aggregate.patient_id != patient_id:
                    raise ValueError(
                        f"Hourly aggregate patient mismatch for device {device.device_id}"
                    )
                if any(
                    getattr(aggregate, field) != values[field]
                    for field in (*_VALUE_FIELDS, "sample_count")
                ):
                    history_changed = True
                    for field, value in values.items():
                        setattr(aggregate, field, value)
                aggregate.is_complete = True

            aggregates.append(aggregate)
            hour += timedelta(hours=1)

        db.flush()
        if not aggregates:
            return None

        latest = aggregates[-1]
        if history_changed or latest.prediction_attempted_at is None:
            history = [
                {
                    field: getattr(aggregate, field)
                    for field in _VALUE_FIELDS
                }
                for aggregate in aggregates
            ]
            prediction = predictor.predict_risk(history)
            latest.prediction_result = prediction
            latest.prediction_attempted_at = _utc_naive(datetime.now(timezone.utc))
            logger.info(
                "Processed %s completed hourly buckets for device %s; model prediction available=%s",
                len(aggregates),
                device.device_id,
                prediction is not None,
            )

        return latest.prediction_result

    @staticmethod
    def _aggregate_values(rows: List[VitalSigns]) -> Dict[str, Any]:
        values: Dict[str, Any] = {
            "heart_rate": None,
            "spo2": None,
            "temperature": None,
            "systolic_bp": None,
            "diastolic_bp": None,
            "sample_count": len(rows),
            "is_complete": True,
        }
        if not rows:
            return values

        for field in ("heart_rate", "spo2", "temperature"):
            observed = [getattr(row, field) for row in rows if getattr(row, field) is not None]
            values[field] = sum(observed) / len(observed) if observed else None

        for field in ("systolic_bp", "diastolic_bp"):
            observed = [
                getattr(row, field)
                for row in reversed(rows)
                if getattr(row, field) is not None
            ]
            values[field] = observed[0] if observed else None

        return values

    @staticmethod
    def get_latest_prediction(
        db: Session,
        patient_id: str,
        device_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        query = db.query(HourlyVitalAggregate).filter(
            HourlyVitalAggregate.patient_id == patient_id,
            HourlyVitalAggregate.prediction_attempted_at.isnot(None),
        )
        if device_id:
            query = query.filter(HourlyVitalAggregate.device_id == device_id)
        latest = query.order_by(HourlyVitalAggregate.hour_start.desc()).first()
        return latest.prediction_result if latest else None


hourly_aggregation_service = HourlyAggregationService()
