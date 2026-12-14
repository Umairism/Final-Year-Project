"""Persist hourly telemetry aggregates and LSTM predictions.

Revision ID: a92d80f1c44b
Revises: f3e1authcore
"""
from alembic import op
import sqlalchemy as sa


revision = "a92d80f1c44b"
down_revision = "f3e1authcore"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "hourly_vital_aggregates",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("patient_id", sa.String(), nullable=False),
        sa.Column("device_id", sa.String(), nullable=False),
        sa.Column("hour_start", sa.DateTime(), nullable=False),
        sa.Column("heart_rate", sa.Float(), nullable=True),
        sa.Column("spo2", sa.Float(), nullable=True),
        sa.Column("temperature", sa.Float(), nullable=True),
        sa.Column("systolic_bp", sa.Float(), nullable=True),
        sa.Column("diastolic_bp", sa.Float(), nullable=True),
        sa.Column("sample_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_complete", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("prediction_result", sa.JSON(), nullable=True),
        sa.Column("prediction_attempted_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["device_id"], ["devices.device_id"]),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("device_id", "hour_start", name="uq_hourly_vitals_device_hour"),
    )
    op.create_index(
        "ix_hourly_vital_aggregates_patient_id",
        "hourly_vital_aggregates",
        ["patient_id"],
    )
    op.create_index(
        "ix_hourly_vital_aggregates_device_id",
        "hourly_vital_aggregates",
        ["device_id"],
    )
    op.create_index(
        "ix_hourly_vital_aggregates_hour_start",
        "hourly_vital_aggregates",
        ["hour_start"],
    )
    op.create_index(
        "ix_hourly_vital_aggregates_id",
        "hourly_vital_aggregates",
        ["id"],
    )


def downgrade():
    op.drop_index("ix_hourly_vital_aggregates_id", table_name="hourly_vital_aggregates")
    op.drop_index("ix_hourly_vital_aggregates_hour_start", table_name="hourly_vital_aggregates")
    op.drop_index("ix_hourly_vital_aggregates_device_id", table_name="hourly_vital_aggregates")
    op.drop_index("ix_hourly_vital_aggregates_patient_id", table_name="hourly_vital_aggregates")
    op.drop_table("hourly_vital_aggregates")
