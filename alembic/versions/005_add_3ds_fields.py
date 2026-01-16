"""add 3DS fields to authorization_attempt

Revision ID: 005_add_3ds_fields
Revises: 004
Create Date: 2026-01-14

Stage 5: Add 3D Secure authentication tracking fields
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '005_add_3ds_fields'
down_revision = '004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add 3DS tracking fields to authorization_attempt table."""

    # Add 3DS status field
    op.add_column(
        'authorization_attempt',
        sa.Column(
            'three_ds_status',
            sa.String(20),
            nullable=False,
            server_default='not_applied',
            comment='3DS authentication status (not_applied, frictionless, challenged, failed, abandoned)'
        )
    )

    # Add 3DS authenticated flag
    op.add_column(
        'authorization_attempt',
        sa.Column(
            'three_ds_authenticated',
            sa.Boolean,
            nullable=False,
            server_default='false',
            comment='True if customer successfully authenticated via 3DS'
        )
    )

    # Add liability shift flag
    op.add_column(
        'authorization_attempt',
        sa.Column(
            'liability_shift_applied',
            sa.Boolean,
            nullable=False,
            server_default='false',
            comment='True if 3DS succeeded and fraud liability shifted to issuer'
        )
    )

    # Add 3DS latency tracking
    op.add_column(
        'authorization_attempt',
        sa.Column(
            'three_ds_latency_ms',
            sa.Integer,
            nullable=True,
            comment='Additional latency from 3DS authentication flow (milliseconds)'
        )
    )

    # Create indexes for common queries
    op.create_index(
        'idx_authorization_attempt_3ds_status',
        'authorization_attempt',
        ['three_ds_status']
    )

    op.create_index(
        'idx_authorization_attempt_liability_shift',
        'authorization_attempt',
        ['liability_shift_applied']
    )


def downgrade() -> None:
    """Remove 3DS tracking fields."""

    # Drop indexes
    op.drop_index('idx_authorization_attempt_liability_shift', 'authorization_attempt')
    op.drop_index('idx_authorization_attempt_3ds_status', 'authorization_attempt')

    # Drop columns
    op.drop_column('authorization_attempt', 'three_ds_latency_ms')
    op.drop_column('authorization_attempt', 'liability_shift_applied')
    op.drop_column('authorization_attempt', 'three_ds_authenticated')
    op.drop_column('authorization_attempt', 'three_ds_status')
