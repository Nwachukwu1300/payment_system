"""Add issuer_profile table for learned behavior patterns.

Revision ID: 002_issuer_profiles
Revises: 001_initial_schema
Create Date: 2026-01-14 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '002_issuer_profiles'
down_revision: Union[str, None] = '001_initial'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create issuer_profile table for learned issuer behavior."""

    op.create_table(
        'issuer_profile',

        # Primary Key
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),

        # Foreign Keys
        sa.Column('issuer_id', postgresql.UUID(as_uuid=True), nullable=False),

        # Metadata
        sa.Column('snapshot_timestamp', sa.DateTime(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),

        # Volume & Confidence
        sa.Column('sample_size', sa.Integer(), nullable=False,
                  comment='Number of authorization attempts in learning window'),
        sa.Column('days_of_data', sa.Integer(), nullable=False,
                  comment='Number of days of historical data used'),
        sa.Column('confidence_score', sa.Numeric(5, 2),
                  comment='Confidence in profile accuracy (0-100, based on sample size and variance)'),

        # Approval Rate - Overall
        sa.Column('approval_rate_overall', sa.Numeric(5, 2),
                  comment='Overall approval rate across all amounts'),

        # Approval Rate - By Amount Band
        sa.Column('approval_rate_0_50', sa.Numeric(5, 2),
                  comment='Approval rate for amounts $0-50'),
        sa.Column('approval_rate_50_200', sa.Numeric(5, 2),
                  comment='Approval rate for amounts $50-200'),
        sa.Column('approval_rate_200_1000', sa.Numeric(5, 2),
                  comment='Approval rate for amounts $200-1000'),
        sa.Column('approval_rate_1000_plus', sa.Numeric(5, 2),
                  comment='Approval rate for amounts $1000+'),

        # Sample Sizes by Amount Band
        sa.Column('sample_size_0_50', sa.Integer(),
                  comment='Sample size for $0-50 band'),
        sa.Column('sample_size_50_200', sa.Integer(),
                  comment='Sample size for $50-200 band'),
        sa.Column('sample_size_200_1000', sa.Integer(),
                  comment='Sample size for $200-1000 band'),
        sa.Column('sample_size_1000_plus', sa.Integer(),
                  comment='Sample size for $1000+ band'),

        # Decline Distribution
        sa.Column('soft_decline_rate', sa.Numeric(5, 2),
                  comment='Percentage of attempts resulting in soft decline'),
        sa.Column('hard_decline_rate', sa.Numeric(5, 2),
                  comment='Percentage of attempts resulting in hard decline'),
        sa.Column('fraud_decline_rate', sa.Numeric(5, 2),
                  comment='Percentage of attempts declined for fraud/security (codes 57, 59)'),
        sa.Column('nsf_decline_rate', sa.Numeric(5, 2),
                  comment='Percentage of attempts declined for insufficient funds (code 51)'),
        sa.Column('limit_decline_rate', sa.Numeric(5, 2),
                  comment='Percentage of attempts declined for exceeds limit (code 61)'),

        # Retry Behavior
        sa.Column('retry_success_rate', sa.Numeric(5, 2),
                  comment='Percentage of retried soft declines that eventually succeed'),
        sa.Column('retry_penalty_rate', sa.Numeric(5, 2),
                  comment='Percentage of retries that result in worse outcome (e.g., soft -> hard)'),
        sa.Column('avg_retries_per_transaction', sa.Numeric(4, 2),
                  comment='Average number of retry attempts per transaction'),
        sa.Column('retried_transaction_count', sa.Integer(),
                  comment='Number of transactions that had retry attempts'),

        # Latency Profile
        sa.Column('avg_latency_ms', sa.Integer(),
                  comment='Average response latency in milliseconds'),
        sa.Column('p50_latency_ms', sa.Integer(),
                  comment='Median (P50) latency in milliseconds'),
        sa.Column('p95_latency_ms', sa.Integer(),
                  comment='P95 latency in milliseconds'),
        sa.Column('p99_latency_ms', sa.Integer(),
                  comment='P99 latency in milliseconds'),
        sa.Column('timeout_rate', sa.Numeric(5, 2),
                  comment='Percentage of attempts resulting in timeout (code 68)'),
        sa.Column('unavailable_rate', sa.Numeric(5, 2),
                  comment='Percentage of attempts where issuer unavailable (code 91)'),

        # Segmentation
        sa.Column('behavior_segment', sa.String(50),
                  comment='Issuer behavior segment: retry_tolerant, retry_hostile, high_fraud_sensitivity, latency_sensitive, low_volume, standard'),
        sa.Column('risk_profile', sa.String(50),
                  comment='Risk classification: conservative (low approval), balanced, permissive (high approval)'),

        # 3DS Uplift (Placeholder)
        sa.Column('three_ds_uplift', sa.Numeric(5, 2),
                  comment='Approval rate uplift when 3DS is used (placeholder for future implementation)'),
        sa.Column('three_ds_sample_size', sa.Integer(),
                  comment='Number of 3DS transactions in sample (placeholder for future implementation)'),

        # Notes
        sa.Column('notes', sa.Text(),
                  comment='Free-form notes about profile anomalies, warnings, or special conditions'),

        # Foreign Key Constraints
        sa.ForeignKeyConstraint(['issuer_id'], ['issuer.id'], name='fk_issuer_profile_issuer'),
        sa.PrimaryKeyConstraint('id', name='pk_issuer_profile')
    )

    # Indexes for common queries
    op.create_index('ix_issuer_profile_issuer_id', 'issuer_profile', ['issuer_id'])
    op.create_index('ix_issuer_profile_snapshot_timestamp', 'issuer_profile', ['snapshot_timestamp'])
    op.create_index('ix_issuer_profile_issuer_snapshot', 'issuer_profile', ['issuer_id', 'snapshot_timestamp'])
    op.create_index('ix_issuer_profile_behavior_segment', 'issuer_profile', ['behavior_segment'])
    op.create_index('ix_issuer_profile_created_at', 'issuer_profile', ['created_at'])


def downgrade() -> None:
    """Drop issuer_profile table."""

    # Drop indexes
    op.drop_index('ix_issuer_profile_created_at', table_name='issuer_profile')
    op.drop_index('ix_issuer_profile_behavior_segment', table_name='issuer_profile')
    op.drop_index('ix_issuer_profile_issuer_snapshot', table_name='issuer_profile')
    op.drop_index('ix_issuer_profile_snapshot_timestamp', table_name='issuer_profile')
    op.drop_index('ix_issuer_profile_issuer_id', table_name='issuer_profile')

    # Drop table
    op.drop_table('issuer_profile')
