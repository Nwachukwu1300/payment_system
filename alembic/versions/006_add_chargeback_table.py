"""add chargeback table

Revision ID: 006_add_chargeback_table
Revises: 005_add_3ds_fields
Create Date: 2026-01-14

Stage 6: Add chargeback tracking with lifecycle stages and fraud labels
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID


# revision identifiers, used by Alembic.
revision = '006_add_chargeback_table'
down_revision = '005_add_3ds_fields'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add chargeback table for tracking disputes and fraud labels."""

    # Create chargeback table
    op.create_table(
        'chargeback',
        sa.Column(
            'id',
            UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
            comment='Unique chargeback identifier',
        ),
        sa.Column(
            'transaction_id',
            UUID(as_uuid=True),
            sa.ForeignKey('transaction.id', ondelete='CASCADE'),
            nullable=False,
            comment='Original transaction that was charged back',
        ),
        sa.Column(
            'authorization_attempt_id',
            UUID(as_uuid=True),
            sa.ForeignKey('authorization_attempt.id', ondelete='SET NULL'),
            nullable=True,
            comment='Authorization attempt that approved the transaction (if any)',
        ),
        sa.Column(
            'reason_code',
            sa.String(50),
            nullable=False,
            comment='Chargeback reason code (fraud vs non-fraud categorization)',
        ),
        sa.Column(
            'status',
            sa.String(30),
            nullable=False,
            server_default='initiated',
            comment='Current lifecycle status',
        ),
        sa.Column(
            'is_fraud',
            sa.Boolean,
            nullable=False,
            comment='True if reason code indicates fraud (derived from reason_code)',
        ),
        sa.Column(
            'chargeback_amount',
            sa.Numeric(10, 2),
            nullable=False,
            comment='Amount disputed by cardholder',
        ),
        sa.Column(
            'chargeback_fee',
            sa.Numeric(10, 2),
            nullable=False,
            server_default='25.00',
            comment='Fee charged to merchant for chargeback',
        ),
        sa.Column(
            'initiated_at',
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
            comment='When chargeback was initiated by cardholder',
        ),
        sa.Column(
            'review_started_at',
            sa.DateTime(timezone=True),
            nullable=True,
            comment='When merchant review period started',
        ),
        sa.Column(
            'representment_submitted_at',
            sa.DateTime(timezone=True),
            nullable=True,
            comment='When merchant submitted representment (if contested)',
        ),
        sa.Column(
            'resolved_at',
            sa.DateTime(timezone=True),
            nullable=True,
            comment='When chargeback was resolved',
        ),
        sa.Column(
            'merchant_won',
            sa.Boolean,
            nullable=True,
            comment='True if merchant won representment, False if lost, None if unresolved',
        ),
        sa.Column(
            'final_amount_lost',
            sa.Numeric(10, 2),
            nullable=True,
            comment='Final amount merchant lost (chargeback_amount + fee if lost, fee only if won, None if unresolved)',
        ),
        sa.Column(
            'cardholder_description',
            sa.Text,
            nullable=True,
            comment='Cardholder\'s description of dispute reason',
        ),
        sa.Column(
            'merchant_response',
            sa.Text,
            nullable=True,
            comment='Merchant\'s response or representment evidence',
        ),
        sa.Column(
            'network_case_id',
            sa.String(100),
            nullable=True,
            comment='Card network\'s case identifier',
        ),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
            comment='When this record was created',
        ),
        sa.Column(
            'updated_at',
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
            comment='When this record was last updated',
        ),
    )

    # Create indexes for common queries
    op.create_index(
        'idx_chargeback_transaction_id',
        'chargeback',
        ['transaction_id'],
    )

    op.create_index(
        'idx_chargeback_authorization_attempt_id',
        'chargeback',
        ['authorization_attempt_id'],
    )

    op.create_index(
        'idx_chargeback_reason_code',
        'chargeback',
        ['reason_code'],
    )

    op.create_index(
        'idx_chargeback_status',
        'chargeback',
        ['status'],
    )

    op.create_index(
        'idx_chargeback_is_fraud',
        'chargeback',
        ['is_fraud'],
    )

    op.create_index(
        'idx_chargeback_initiated_at',
        'chargeback',
        ['initiated_at'],
    )

    op.create_index(
        'idx_chargeback_resolved_at',
        'chargeback',
        ['resolved_at'],
    )

    # Composite index for fraud label queries (transaction + fraud flag)
    op.create_index(
        'idx_chargeback_transaction_fraud',
        'chargeback',
        ['transaction_id', 'is_fraud'],
    )


def downgrade() -> None:
    """Remove chargeback table."""

    # Drop indexes
    op.drop_index('idx_chargeback_transaction_fraud', 'chargeback')
    op.drop_index('idx_chargeback_resolved_at', 'chargeback')
    op.drop_index('idx_chargeback_initiated_at', 'chargeback')
    op.drop_index('idx_chargeback_is_fraud', 'chargeback')
    op.drop_index('idx_chargeback_status', 'chargeback')
    op.drop_index('idx_chargeback_reason_code', 'chargeback')
    op.drop_index('idx_chargeback_authorization_attempt_id', 'chargeback')
    op.drop_index('idx_chargeback_transaction_id', 'chargeback')

    # Drop table
    op.drop_table('chargeback')
