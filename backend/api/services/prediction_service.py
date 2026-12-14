import numpy as np
import joblib
import logging
import os
try:
    import tensorflow as tf
except Exception as e:
    tf = None
    logging.getLogger(__name__).warning(f"TensorFlow native import unavailable: {e}. Falling back to clinical rules/mock prediction.")

from typing import List, Dict, Any, Tuple

from api.config import get_settings

logger = logging.getLogger(__name__)

# Must match scripts/train_model.py CLINICAL_FALLBACKS.
# Only used when imputer.pkl is unavailable (i.e. the model predates the
# imputation artifact); a warning is logged when this path is taken.
CLINICAL_FALLBACKS = {
    'heart_rate': 75.0,
    'spo2': 98.0,
    'temperature': 37.0,
    'systolic_bp': 120.0,
    'diastolic_bp': 80.0,
}

class PredictionService:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(PredictionService, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
            
        self.settings = get_settings()
        self.model = None
        self.scaler = None
        self.label_encoder = None
        self.medians = dict(CLINICAL_FALLBACKS)
        self.imputation_source = 'clinical_fallback'
        self.sequence_length = 60
        self.history_hours_required = self.sequence_length
        self.features = ['heart_rate', 'spo2', 'temperature', 'systolic_bp', 'diastolic_bp']
        self.include_missing_indicators = False
        self.include_age_channels = False
        self.ffill_limit = 0
        self.age_cap_hours = 0
        self.class_scale = None
        self.n_input_features = len(self.features)
        self._initialized = True

    def load_artifacts(self) -> bool:
        """Load the ML model, scaler, and label encoder into memory."""
        try:
            # Resolve absolute paths assuming the backend runs from healsense/backend
            # __file__ is backend/api/services/prediction_service.py
            # 4 dirnames up gets us to healsense/
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
            model_path = os.path.normpath(os.path.join(base_dir, self.settings.LSTM_MODEL_PATH.replace('../', '')))
            scaler_path = os.path.normpath(os.path.join(base_dir, self.settings.SCALER_PATH.replace('../', '')))
            encoder_path = os.path.normpath(os.path.join(base_dir, self.settings.ENCODER_PATH.replace('../', '')))
            imputer_path = os.path.normpath(os.path.join(base_dir, self.settings.IMPUTER_PATH.replace('../', '')))
            
            logger.info(f"Loading PredictionService artifacts from {os.path.dirname(model_path)}")
            
            if not os.path.exists(model_path):
                logger.error(f"Model file not found: {model_path}")
                return False

            self.model = tf.keras.models.load_model(model_path)
            self.scaler = joblib.load(scaler_path)
            self.label_encoder = joblib.load(encoder_path)

            # Imputation artifact keeps inference identical to training.
            # Without it the model still runs, but with clinical fallbacks only.
            if os.path.exists(imputer_path):
                imputer = joblib.load(imputer_path)
                loaded_medians = imputer.get('medians', {}) if isinstance(imputer, dict) else {}
                self.medians = {**CLINICAL_FALLBACKS, **loaded_medians}
                self.imputation_source = 'training_median_artifact'

                # The artifact declares the model's expected input contract.
                # This lets the service run legacy value/indicator models and
                # the v1.2 hourly value/age-channel model from artifact metadata.
                if isinstance(imputer, dict):
                    declared_len = imputer.get('sequence_length')
                    if declared_len:
                        self.sequence_length = int(declared_len)
                    self.history_hours_required = int(
                        imputer.get('history_hours_required', self.sequence_length)
                    )
                    self.include_missing_indicators = bool(
                        imputer.get('include_missing_indicators', False)
                    )
                    self.include_age_channels = bool(
                        imputer.get('include_age_channels', False)
                    )
                    self.ffill_limit = int(imputer.get('ffill_limit', 0))
                    self.age_cap_hours = int(imputer.get('age_cap_hours', 0))
                    self.class_scale = np.asarray(
                        imputer.get('class_scale', []),
                        dtype=np.float32,
                    )
                    declared_features = imputer.get('feature_order')
                    if declared_features:
                        self.features = list(declared_features)
                    self.n_input_features = int(
                        imputer.get('n_features',
                                    len(self.features) * (2 if self.include_missing_indicators else 1))
                    )
                logger.info(
                    f"Imputation artifact loaded ({imputer_path}) — "
                    f"seq_len={self.sequence_length}, features={len(self.features)}, "
                    f"history_hours={self.history_hours_required}, "
                    f"missing_indicators={self.include_missing_indicators}, "
                    f"age_channels={self.include_age_channels}"
                )
                if self.include_age_channels and (
                    self.age_cap_hours <= 0
                    or self.ffill_limit < 0
                    or self.history_hours_required < self.sequence_length
                ):
                    raise ValueError("Invalid age-channel preprocessing metadata")
            else:
                self.medians = dict(CLINICAL_FALLBACKS)
                self.imputation_source = 'clinical_fallback'
                logger.warning(
                    f"Imputation artifact not found: {imputer_path}. Falling back to clinical "
                    f"defaults — this may cause train/serve skew. Re-run scripts/train_model.py."
                )

            model_input_shape = getattr(self.model, "input_shape", None)
            if (
                model_input_shape
                and len(model_input_shape) == 3
                and model_input_shape[-1] is not None
                and model_input_shape[-1] != self.n_input_features
            ):
                raise ValueError(
                    "Model input feature count does not match the imputation artifact"
                )
            if (
                model_input_shape
                and len(model_input_shape) == 3
                and model_input_shape[-2] is not None
                and model_input_shape[-2] != self.sequence_length
            ):
                raise ValueError(
                    "Model input sequence length does not match the imputation artifact"
                )
            
            logger.info("PredictionService artifacts loaded successfully.")
            return True
        except Exception as e:
            logger.error(f"Failed to load PredictionService artifacts: {e}", exc_info=True)
            return False

    def _resolve_feature(self, record: Dict[str, Any], feature: str) -> float:
        """
        Return a usable numeric value for a feature, applying the imputer loaded
        from training. Missing / None / NaN values fall back to the training
        median (NOT 0.0, which previous versions used and which corrupted every
        prediction through train/serve skew).
        """
        default = float(self.medians.get(feature, CLINICAL_FALLBACKS.get(feature, 0.0)))
        value = record.get(feature, None)
        if value is None:
            return default
        try:
            value = float(value)
        except (TypeError, ValueError):
            return default
        if np.isnan(value):
            return default
        return value

    def _resolve_feature_with_flag(self, record: Dict[str, Any], feature: str) -> Tuple[float, bool]:
        """
        Return (value, was_missing) for legacy models with indicator channels.
        """
        default = float(self.medians.get(feature, CLINICAL_FALLBACKS.get(feature, 0.0)))
        value = record.get(feature, None)
        if value is None:
            return default, True
        try:
            value = float(value)
        except (TypeError, ValueError):
            return default, True
        if np.isnan(value):
            return default, True
        return value, False

    def predict_risk(self, vitals_history: List[Dict[str, float]]) -> Dict[str, Any]:
        """
        Predict health risk from an oldest-first hourly vital-sign history.
        
        Args:
            vitals_history: Hourly dicts with heart_rate, spo2, temperature,
                systolic_bp, and diastolic_bp; missing measurements stay None.
            
        Returns:
            Dict containing predicted_class, probability, full_probability_distribution, model_version
        """
        if not self.model or not self.scaler or not self.label_encoder:
            logger.warning("PredictionService is not fully loaded. Skipping prediction.")
            return None
            
        required_history = (
            self.history_hours_required
            if self.include_age_channels
            else self.sequence_length
        )
        if len(vitals_history) < required_history:
            logger.info(
                "Not enough hourly history for prediction: %s < %s",
                len(vitals_history),
                required_history,
            )
            return None
            
        try:
            if self.include_age_channels:
                seq = self._build_age_channel_input(vitals_history)
            else:
                seq = self._build_standard_input(vitals_history)

            model_probs = self.model.predict(seq, verbose=0)[0]
            decision_scores = model_probs
            if self.class_scale is not None and self.class_scale.size:
                if len(self.class_scale) != len(model_probs):
                    raise ValueError(
                        "Imputer class_scale length does not match model output classes"
                    )
                decision_scores = model_probs * self.class_scale

            pred_class_idx = np.argmax(decision_scores)
            pred_class_label = self.label_encoder.inverse_transform([pred_class_idx])[0]

            distribution = {
                self.label_encoder.inverse_transform([i])[0]: float(probability)
                for i, probability in enumerate(model_probs)
            }

            return {
                "predicted_class": pred_class_label,
                "probability": float(model_probs[pred_class_idx]),
                "full_probability_distribution": distribution,
                "model_version": self.settings.MODEL_VERSION,
                "imputation_source": self.imputation_source
            }

        except Exception as e:
            logger.error(f"Error during risk prediction inference: {e}", exc_info=True)
            return None

    def _build_standard_input(self, vitals_history: List[Dict[str, float]]) -> np.ndarray:
        """Build the legacy scaled-value and optional missing-indicator channels."""
        n_steps = self.sequence_length
        recent = vitals_history[-n_steps:]

        raw = np.zeros((n_steps, len(self.features)), dtype=np.float32)
        ind = np.zeros((n_steps, len(self.features)), dtype=np.float32)

        for i, rec in enumerate(recent):
            for j, f in enumerate(self.features):
                filled, was_missing = self._resolve_feature_with_flag(rec, f)
                raw[i, j] = filled
                ind[i, j] = 1.0 if was_missing else 0.0

        scaled = self.scaler.transform(raw)
        channels = (
            np.concatenate([scaled, ind], axis=1)
            if self.include_missing_indicators
            else scaled
        )
        return channels.reshape(1, n_steps, channels.shape[1])

    def _build_age_channel_input(self, vitals_history: List[Dict[str, float]]) -> np.ndarray:
        """Match the v1.2 hourly forward-fill and age-channel training pipeline."""
        history = vitals_history[-self.history_hours_required:]
        n_rows = len(history)
        n_features = len(self.features)
        raw = np.full((n_rows, n_features), np.nan, dtype=np.float32)

        for row_index, record in enumerate(history):
            for feature_index, feature in enumerate(self.features):
                value = record.get(feature)
                if value is None:
                    continue
                try:
                    value = float(value)
                except (TypeError, ValueError):
                    continue
                if np.isfinite(value):
                    raw[row_index, feature_index] = value

        observed = ~np.isnan(raw)
        time_indices = np.arange(n_rows, dtype=np.int32)[:, None]
        last_observed = np.maximum.accumulate(
            np.where(observed, time_indices, -1),
            axis=0,
        )
        ages = np.minimum(
            np.where(last_observed >= 0, time_indices - last_observed, self.age_cap_hours),
            self.age_cap_hours,
        ).astype(np.float32) / self.age_cap_hours

        filled = raw.copy()
        source_indices = np.maximum(last_observed, 0)
        column_indices = np.arange(n_features)[None, :]
        source_values = raw[source_indices, column_indices]
        age_in_hours = time_indices - last_observed
        forward_fill = (
            ~observed
            & (last_observed >= 0)
            & (age_in_hours <= self.ffill_limit)
        )
        filled[forward_fill] = source_values[forward_fill]

        values = filled[-self.sequence_length:]
        ages = ages[-self.sequence_length:]
        medians = np.asarray(
            [self.medians.get(feature, 0.0) for feature in self.features],
            dtype=np.float32,
        )
        values = np.where(np.isnan(values), medians, values)
        scaled = self.scaler.transform(values)
        channels = np.concatenate([scaled, ages], axis=1)
        return channels.reshape(1, self.sequence_length, self.n_input_features)

prediction_service = PredictionService()
