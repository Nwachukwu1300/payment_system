"""
Payment-specific enums for the authorization simulator.

These enums represent standard payment industry codes and classifications
based on card network specifications (Visa, Mastercard, etc.).
"""

import enum


class NetworkCode(str, enum.Enum):
    """
    Card network identifiers.

    Represents the major card networks that route transactions.
    """

    VISA = "visa"
    MASTERCARD = "mastercard"
    AMEX = "amex"
    DISCOVER = "discover"
    JCB = "jcb"
    UNIONPAY = "unionpay"


class ResponseCode(str, enum.Enum):
    """
    Authorization response codes.

    Based on ISO 8583 response codes and card network specifications.
    These codes indicate the outcome of an authorization attempt.
    """

    # Approval
    APPROVED = "00"  # Transaction approved

    # Soft declines (retriable - temporary issues)
    INSUFFICIENT_FUNDS = "51"  # Not enough balance
    EXCEEDS_LIMIT = "61"  # Exceeds withdrawal/purchase limit
    ISSUER_UNAVAILABLE = "91"  # Issuer or switch inoperative
    TIMEOUT = "68"  # Response timeout
    CONTACT_ISSUER = "01"  # Refer to card issuer

    # Hard declines (not retriable - permanent issues)
    INVALID_CARD = "14"  # Invalid card number
    EXPIRED_CARD = "54"  # Card expired
    FRAUD_SUSPECTED = "59"  # Suspected fraud
    LOST_CARD = "41"  # Lost card, pick up
    STOLEN_CARD = "43"  # Stolen card, pick up
    RESTRICTED_CARD = "62"  # Restricted card
    DO_NOT_HONOR = "05"  # Do not honor (generic decline)
    INVALID_AMOUNT = "13"  # Invalid amount
    INVALID_MERCHANT = "03"  # Invalid merchant
    ISSUER_DECLINED = "04"  # Issuer declined for unspecified reason

    # System errors
    SYSTEM_ERROR = "96"  # System malfunction
    NETWORK_ERROR = "92"  # Network routing error


class DeclineType(str, enum.Enum):
    """
    Classification of decline types.

    This classification is critical for retry strategy:
    - SOFT_DECLINE: Temporary issue, retry may succeed
    - HARD_DECLINE: Permanent issue, retry will not succeed
    - APPROVAL: Transaction approved (not a decline)
    """

    APPROVAL = "approval"
    SOFT_DECLINE = "soft_decline"
    HARD_DECLINE = "hard_decline"


class RetryReason(str, enum.Enum):
    """
    Reasons for retrying an authorization attempt.

    Used to track why a retry was initiated, which helps in
    analyzing retry effectiveness and building ML models.
    """

    TIMEOUT = "timeout"  # Previous attempt timed out
    NETWORK_ERROR = "network_error"  # Network/routing error
    SOFT_DECLINE = "soft_decline"  # Soft decline from issuer
    ISSUER_UNAVAILABLE = "issuer_unavailable"  # Issuer was unavailable
    ROUTING_OPTIMIZATION = "routing_optimization"  # Trying alternate route
    THREE_DS_RETRY = "three_ds_retry"  # Retrying with 3DS after decline


class ThreeDSStatus(str, enum.Enum):
    """
    3D Secure (3DS) authentication status.

    Tracks the outcome of the 3DS authentication flow:
    - NOT_APPLIED: 3DS was not used for this attempt
    - FRICTIONLESS: 3DS authenticated without customer challenge
    - CHALLENGED: Customer was challenged and authenticated successfully
    - FAILED: 3DS authentication failed
    - ABANDONED: Customer abandoned the 3DS flow
    """

    NOT_APPLIED = "not_applied"
    FRICTIONLESS = "frictionless"
    CHALLENGED = "challenged"
    FAILED = "failed"
    ABANDONED = "abandoned"


class ChargebackReasonCode(str, enum.Enum):
    """
    Chargeback reason codes.

    Based on card network chargeback reason codes (Visa, Mastercard).
    Categorized by fraud vs non-fraud disputes.
    """

    # FRAUD CHARGEBACKS (card-not-present fraud)
    FRAUD_CARD_NOT_PRESENT = "fraud_card_not_present"  # Cardholder didn't authorize
    FRAUD_CARD_STOLEN = "fraud_card_stolen"  # Card was stolen
    FRAUD_ACCOUNT_TAKEOVER = "fraud_account_takeover"  # Account compromised

    # NON-FRAUD CHARGEBACKS
    NOT_AS_DESCRIBED = "not_as_described"  # Product/service not as described
    NOT_RECEIVED = "not_received"  # Product/service not received
    DUPLICATE_PROCESSING = "duplicate_processing"  # Charged twice
    CREDIT_NOT_PROCESSED = "credit_not_processed"  # Refund not processed
    CANCELLED_RECURRING = "cancelled_recurring"  # Subscription cancelled but charged
    PROCESSING_ERROR = "processing_error"  # Technical processing error


class ChargebackStatus(str, enum.Enum):
    """
    Chargeback lifecycle status.

    Represents the stages a chargeback goes through:
    - INITIATED: Cardholder disputes transaction
    - UNDER_REVIEW: Merchant reviews and may submit representment
    - REPRESENTMENT: Merchant contests the chargeback
    - RESOLVED_MERCHANT_WIN: Merchant wins, funds returned
    - RESOLVED_MERCHANT_LOSS: Merchant loses, funds deducted
    - EXPIRED: Chargeback expired without resolution
    """

    INITIATED = "initiated"
    UNDER_REVIEW = "under_review"
    REPRESENTMENT = "representment"
    RESOLVED_MERCHANT_WIN = "resolved_merchant_win"
    RESOLVED_MERCHANT_LOSS = "resolved_merchant_loss"
    EXPIRED = "expired"


class EventType(str, enum.Enum):
    """
    Payment event types for the event log.

    Used to track all state changes in the payment lifecycle.
    This enables full auditability and analytics.
    """

    TRANSACTION_CREATED = "transaction_created"
    ATTEMPT_STARTED = "attempt_started"
    ATTEMPT_COMPLETED = "attempt_completed"
    RETRY_SCHEDULED = "retry_scheduled"
    RESULT_RECEIVED = "result_received"
    THREE_DS_INITIATED = "three_ds_initiated"
    THREE_DS_COMPLETED = "three_ds_completed"
    CHARGEBACK_INITIATED = "chargeback_initiated"
    CHARGEBACK_REPRESENTMENT = "chargeback_representment"
    CHARGEBACK_RESOLVED = "chargeback_resolved"


# Mapping of response codes to decline types
# This is used to automatically classify declines
RESPONSE_CODE_TO_DECLINE_TYPE = {
    # Approvals
    ResponseCode.APPROVED: DeclineType.APPROVAL,
    # Soft declines
    ResponseCode.INSUFFICIENT_FUNDS: DeclineType.SOFT_DECLINE,
    ResponseCode.EXCEEDS_LIMIT: DeclineType.SOFT_DECLINE,
    ResponseCode.ISSUER_UNAVAILABLE: DeclineType.SOFT_DECLINE,
    ResponseCode.TIMEOUT: DeclineType.SOFT_DECLINE,
    ResponseCode.CONTACT_ISSUER: DeclineType.SOFT_DECLINE,
    # Hard declines
    ResponseCode.INVALID_CARD: DeclineType.HARD_DECLINE,
    ResponseCode.EXPIRED_CARD: DeclineType.HARD_DECLINE,
    ResponseCode.FRAUD_SUSPECTED: DeclineType.HARD_DECLINE,
    ResponseCode.LOST_CARD: DeclineType.HARD_DECLINE,
    ResponseCode.STOLEN_CARD: DeclineType.HARD_DECLINE,
    ResponseCode.RESTRICTED_CARD: DeclineType.HARD_DECLINE,
    ResponseCode.DO_NOT_HONOR: DeclineType.HARD_DECLINE,
    ResponseCode.INVALID_AMOUNT: DeclineType.HARD_DECLINE,
    ResponseCode.INVALID_MERCHANT: DeclineType.HARD_DECLINE,
    ResponseCode.ISSUER_DECLINED: DeclineType.HARD_DECLINE,
    ResponseCode.SYSTEM_ERROR: DeclineType.SOFT_DECLINE,
    ResponseCode.NETWORK_ERROR: DeclineType.SOFT_DECLINE,
}


def get_decline_type(response_code: ResponseCode) -> DeclineType:
    """
    Get the decline type for a response code.

    Args:
        response_code: The response code from the issuer

    Returns:
        The corresponding decline type classification
    """
    return RESPONSE_CODE_TO_DECLINE_TYPE.get(
        response_code, DeclineType.HARD_DECLINE
    )
