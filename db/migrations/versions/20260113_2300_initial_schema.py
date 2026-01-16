"""Initial schema for payment authorization simulator

Revision ID: 001_initial
Revises:
Create Date: 2026-01-13 23:00:00.000000

This migration creates all core tables for the payment authorization platform:
- Reference entities: merchant, issuer, card_network, acquirer
- Transaction entities: transaction, authorization_attempt, authorization_result
- Event log: payment_event

Design principles:
- UUID primary keys for all tables
- Proper foreign key constraints with cascading rules
- Indexes optimized for analytics queries
- Enums for standardized codes
- Append-only design (no updates to historical data)
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '001_initial'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create all initial tables and indexes."""

    # Create enums
    network_code_enum = postgresql.ENUM(
        'visa', 'mastercard', 'amex', 'discover', 'jcb', 'unionpay',
        name='network_code_enum',
        create_type=True
    )

    response_code_enum = postgresql.ENUM(
        '00', '01', '03', '04', '05', '13', '14', '41', '43',
        '51', '54', '59', '61', '62', '68', '91', '92', '96',
        name='response_code_enum',
        create_type=True
    )

    decline_type_enum = postgresql.ENUM(
        'approval', 'soft_decline', 'hard_decline',
        name='decline_type_enum',
        create_type=True
    )

    retry_reason_enum = postgresql.ENUM(
        'timeout', 'network_error', 'soft_decline',
        'issuer_unavailable', 'routing_optimization', 'three_ds_retry',
        name='retry_reason_enum',
        create_type=True
    )

    event_type_enum = postgresql.ENUM(
        'transaction_created', 'attempt_started', 'attempt_completed',
        'retry_scheduled', 'result_received', 'three_ds_initiated',
        'three_ds_completed',
        name='event_type_enum',
        create_type=True
    )

    # Create tables

    # Reference entities
    op.create_table(
        'merchant',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  comment='Unique merchant identifier'),
        sa.Column('merchant_code', sa.String(50), nullable=False, unique=True,
                  comment='External merchant code/ID'),
        sa.Column('name', sa.String(255), nullable=False,
                  comment='Merchant business name'),
        sa.Column('country', sa.String(2), nullable=False,
                  comment='ISO 3166-1 alpha-2 country code'),
        sa.Column('mcc', sa.String(4), nullable=False,
                  comment='Merchant Category Code'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now(),
                  comment='When merchant was onboarded'),
    )
    op.create_index('ix_merchant_merchant_code', 'merchant', ['merchant_code'])
    op.create_index('ix_merchant_country', 'merchant', ['country'])
    op.create_index('ix_merchant_mcc', 'merchant', ['mcc'])

    op.create_table(
        'issuer',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  comment='Unique issuer identifier'),
        sa.Column('issuer_code', sa.String(50), nullable=False, unique=True,
                  comment='External issuer code/ID'),
        sa.Column('name', sa.String(255), nullable=False,
                  comment='Issuer institution name'),
        sa.Column('country', sa.String(2), nullable=False,
                  comment='ISO 3166-1 alpha-2 country code'),
        sa.Column('bin_ranges', postgresql.JSONB, nullable=True,
                  comment='JSON array of BIN ranges this issuer owns'),
        sa.Column('notes', sa.Text, nullable=True,
                  comment='Internal notes about issuer behavior'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now(),
                  comment='When issuer was added to system'),
    )
    op.create_index('ix_issuer_issuer_code', 'issuer', ['issuer_code'])
    op.create_index('ix_issuer_country', 'issuer', ['country'])

    op.create_table(
        'card_network',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  comment='Unique network identifier'),
        sa.Column('network_code', network_code_enum, nullable=False, unique=True,
                  comment='Standardized network code'),
        sa.Column('name', sa.String(100), nullable=False,
                  comment='Network display name'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now(),
                  comment='When network was added to system'),
    )
    op.create_index('ix_card_network_network_code', 'card_network', ['network_code'])

    op.create_table(
        'acquirer',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  comment='Unique acquirer identifier'),
        sa.Column('acquirer_code', sa.String(50), nullable=False, unique=True,
                  comment='External acquirer code/ID'),
        sa.Column('name', sa.String(255), nullable=False,
                  comment='Acquirer institution name'),
        sa.Column('country', sa.String(2), nullable=False,
                  comment='ISO 3166-1 alpha-2 country code'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now(),
                  comment='When acquirer was added to system'),
    )
    op.create_index('ix_acquirer_acquirer_code', 'acquirer', ['acquirer_code'])
    op.create_index('ix_acquirer_country', 'acquirer', ['country'])

    # Transaction entities
    op.create_table(
        'transaction',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  comment='Unique transaction identifier'),
        sa.Column('merchant_id', postgresql.UUID(as_uuid=True), nullable=False,
                  comment='Merchant receiving the payment'),
        sa.Column('amount', sa.Numeric(precision=12, scale=2), nullable=False,
                  comment='Transaction amount'),
        sa.Column('currency', sa.String(3), nullable=False,
                  comment='ISO 4217 currency code'),
        sa.Column('customer_country', sa.String(2), nullable=False,
                  comment='Customer country code'),
        sa.Column('card_bin', sa.String(6), nullable=False,
                  comment='First 6 digits of card (BIN)'),
        sa.Column('card_last4', sa.String(4), nullable=False,
                  comment='Last 4 digits of card'),
        sa.Column('mcc', sa.String(4), nullable=False,
                  comment='Merchant Category Code'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now(),
                  comment='When transaction was initiated'),
        sa.ForeignKeyConstraint(['merchant_id'], ['merchant.id'],
                                ondelete='RESTRICT'),
        sa.CheckConstraint('amount > 0', name='ck_transaction_amount_positive'),
    )
    op.create_index('ix_transaction_merchant_id', 'transaction', ['merchant_id'])
    op.create_index('ix_transaction_currency', 'transaction', ['currency'])
    op.create_index('ix_transaction_customer_country', 'transaction', ['customer_country'])
    op.create_index('ix_transaction_card_bin', 'transaction', ['card_bin'])
    op.create_index('ix_transaction_mcc', 'transaction', ['mcc'])
    op.create_index('ix_transaction_created_at', 'transaction', ['created_at'])

    op.create_table(
        'authorization_attempt',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  comment='Unique attempt identifier'),
        sa.Column('transaction_id', postgresql.UUID(as_uuid=True), nullable=False,
                  comment='Parent transaction'),
        sa.Column('acquirer_id', postgresql.UUID(as_uuid=True), nullable=False,
                  comment='Acquirer routing this attempt'),
        sa.Column('network_id', postgresql.UUID(as_uuid=True), nullable=False,
                  comment='Card network routing this attempt'),
        sa.Column('issuer_id', postgresql.UUID(as_uuid=True), nullable=False,
                  comment='Issuer making authorization decision'),
        sa.Column('attempt_number', sa.Integer, nullable=False,
                  comment='Sequence number (1, 2, 3, etc.)'),
        sa.Column('amount', sa.Numeric(precision=12, scale=2), nullable=False,
                  comment='Amount for this attempt'),
        sa.Column('currency', sa.String(3), nullable=False,
                  comment='Currency code'),
        sa.Column('country', sa.String(2), nullable=False,
                  comment='Country code'),
        sa.Column('mcc', sa.String(4), nullable=False,
                  comment='Merchant Category Code'),
        sa.Column('is_retry', sa.Boolean, nullable=False, server_default='false',
                  comment='True if this is a retry'),
        sa.Column('retry_reason', retry_reason_enum, nullable=True,
                  comment='Reason for retry'),
        sa.Column('previous_attempt_id', postgresql.UUID(as_uuid=True), nullable=True,
                  comment='Previous attempt in retry chain'),
        sa.Column('is_3ds_applied', sa.Boolean, nullable=False, server_default='false',
                  comment='True if 3DS was applied'),
        sa.Column('three_ds_version', sa.String(10), nullable=True,
                  comment='3DS version if applied'),
        sa.Column('routing_strategy', sa.String(100), nullable=True,
                  comment='Routing strategy used'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now(),
                  comment='When attempt was initiated'),
        sa.ForeignKeyConstraint(['transaction_id'], ['transaction.id'],
                                ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['acquirer_id'], ['acquirer.id'],
                                ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['network_id'], ['card_network.id'],
                                ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['issuer_id'], ['issuer.id'],
                                ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['previous_attempt_id'], ['authorization_attempt.id'],
                                ondelete='SET NULL'),
        sa.CheckConstraint('amount > 0', name='ck_authorization_attempt_amount_positive'),
        sa.CheckConstraint('attempt_number > 0', name='ck_authorization_attempt_number_positive'),
    )
    op.create_index('ix_authorization_attempt_transaction_id', 'authorization_attempt', ['transaction_id'])
    op.create_index('ix_authorization_attempt_acquirer_id', 'authorization_attempt', ['acquirer_id'])
    op.create_index('ix_authorization_attempt_network_id', 'authorization_attempt', ['network_id'])
    op.create_index('ix_authorization_attempt_issuer_id', 'authorization_attempt', ['issuer_id'])
    op.create_index('ix_authorization_attempt_country', 'authorization_attempt', ['country'])
    op.create_index('ix_authorization_attempt_mcc', 'authorization_attempt', ['mcc'])
    op.create_index('ix_authorization_attempt_is_retry', 'authorization_attempt', ['is_retry'])
    op.create_index('ix_authorization_attempt_retry_reason', 'authorization_attempt', ['retry_reason'])
    op.create_index('ix_authorization_attempt_is_3ds_applied', 'authorization_attempt', ['is_3ds_applied'])
    op.create_index('ix_authorization_attempt_created_at', 'authorization_attempt', ['created_at'])
    op.create_index('ix_authorization_attempt_previous_attempt_id', 'authorization_attempt', ['previous_attempt_id'])

    op.create_table(
        'authorization_result',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  comment='Unique result identifier'),
        sa.Column('authorization_attempt_id', postgresql.UUID(as_uuid=True),
                  nullable=False, unique=True,
                  comment='Authorization attempt this result belongs to'),
        sa.Column('approved', sa.Boolean, nullable=False,
                  comment='True if approved'),
        sa.Column('response_code', response_code_enum, nullable=False,
                  comment='ISO 8583 response code'),
        sa.Column('decline_type', decline_type_enum, nullable=False,
                  comment='Classification of outcome'),
        sa.Column('decline_reason', sa.Text, nullable=True,
                  comment='Human-readable decline reason'),
        sa.Column('latency_ms', sa.Integer, nullable=False,
                  comment='Latency in milliseconds'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now(),
                  comment='When result was received'),
        sa.ForeignKeyConstraint(['authorization_attempt_id'], ['authorization_attempt.id'],
                                ondelete='CASCADE'),
        sa.CheckConstraint('latency_ms >= 0', name='ck_authorization_result_latency_nonnegative'),
    )
    op.create_index('ix_authorization_result_authorization_attempt_id',
                    'authorization_result', ['authorization_attempt_id'], unique=True)
    op.create_index('ix_authorization_result_approved', 'authorization_result', ['approved'])
    op.create_index('ix_authorization_result_response_code', 'authorization_result', ['response_code'])
    op.create_index('ix_authorization_result_decline_type', 'authorization_result', ['decline_type'])
    op.create_index('ix_authorization_result_created_at', 'authorization_result', ['created_at'])

    # Event log
    op.create_table(
        'payment_event',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  comment='Unique event identifier'),
        sa.Column('transaction_id', postgresql.UUID(as_uuid=True), nullable=False,
                  comment='Transaction this event belongs to'),
        sa.Column('authorization_attempt_id', postgresql.UUID(as_uuid=True), nullable=True,
                  comment='Authorization attempt this event relates to'),
        sa.Column('event_type', event_type_enum, nullable=False,
                  comment='Type of event'),
        sa.Column('event_data', postgresql.JSONB, nullable=False, server_default='{}',
                  comment='Event-specific metadata'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now(),
                  comment='When event occurred'),
        sa.ForeignKeyConstraint(['transaction_id'], ['transaction.id'],
                                ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['authorization_attempt_id'], ['authorization_attempt.id'],
                                ondelete='CASCADE'),
    )
    op.create_index('ix_payment_event_transaction_id', 'payment_event', ['transaction_id'])
    op.create_index('ix_payment_event_authorization_attempt_id', 'payment_event', ['authorization_attempt_id'])
    op.create_index('ix_payment_event_event_type', 'payment_event', ['event_type'])
    op.create_index('ix_payment_event_created_at', 'payment_event', ['created_at'])


def downgrade() -> None:
    """Drop all tables and enums."""

    # Drop tables in reverse order (respecting foreign keys)
    op.drop_table('payment_event')
    op.drop_table('authorization_result')
    op.drop_table('authorization_attempt')
    op.drop_table('transaction')
    op.drop_table('acquirer')
    op.drop_table('card_network')
    op.drop_table('issuer')
    op.drop_table('merchant')

    # Drop enums
    op.execute('DROP TYPE IF EXISTS event_type_enum')
    op.execute('DROP TYPE IF EXISTS retry_reason_enum')
    op.execute('DROP TYPE IF EXISTS decline_type_enum')
    op.execute('DROP TYPE IF EXISTS response_code_enum')
    op.execute('DROP TYPE IF EXISTS network_code_enum')
