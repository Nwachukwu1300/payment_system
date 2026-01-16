"""
Global retry policy for authorization attempts.

This implements a naive baseline retry strategy that applies the same rules
to all issuers. This baseline exists to be beaten by issuer-specific optimization.

Design Principles:
- Global rules (not issuer-specific)
- Conservative (avoid wasted retries)
- Deterministic (same input = same retry decision)
- Simple (rules-based, not ML)
"""

from dataclasses import dataclass
from typing import List, Optional

from db.models.enums import ResponseCode, RetryReason


@dataclass
class RetryPolicy:
    """
    Global retry policy configuration.

    This is intentionally simple and applies uniformly to all transactions.
    A more sophisticated system would adapt based on issuer behavior.
    """

    max_attempts: int = 3  # Maximum total attempts (1 original + 2 retries)
    retry_delays_ms: List[int] = None  # Delay before each retry

    def __post_init__(self):
        """Set default retry delays if not provided."""
        if self.retry_delays_ms is None:
            # Exponential backoff: 100ms, 500ms, 1000ms
            self.retry_delays_ms = [100, 500, 1000]

    def should_retry(
        self, response_code: ResponseCode, attempt_number: int
    ) -> tuple[bool, Optional[RetryReason]]:
        """
        Determine if a failed authorization should be retried.

        Args:
            response_code: The response code from the issuer
            attempt_number: Current attempt number (1 = first attempt)

        Returns:
            Tuple of (should_retry, retry_reason)
            - should_retry: True if retry is allowed
            - retry_reason: Reason for retry (if should_retry is True)
        """
        # Check if we've hit max attempts
        if attempt_number >= self.max_attempts:
            return False, None

        # Determine retry eligibility based on response code
        retry_reason = self._get_retry_reason(response_code)

        if retry_reason is not None:
            return True, retry_reason
        else:
            return False, None

    def _get_retry_reason(self, response_code: ResponseCode) -> Optional[RetryReason]:
        """
        Get retry reason for a response code.

        Returns None if the response code should NOT be retried.

        Retry Strategy (Global Baseline):

        ALWAYS RETRY:
        - TIMEOUT: Network/issuer timeout (may succeed on retry)
        - ISSUER_UNAVAILABLE: Issuer system down (may be back up)
        - NETWORK_ERROR: Routing issue (may resolve)
        - SYSTEM_ERROR: Internal error (may be transient)

        SOMETIMES RETRY (Limited):
        - CONTACT_ISSUER: Generic soft decline (1 retry only)

        NEVER RETRY:
        - INSUFFICIENT_FUNDS: Customer has no money (won't change)
        - FRAUD_SUSPECTED: Flagged as fraud (won't change)
        - STOLEN_CARD: Card is stolen (won't change)
        - LOST_CARD: Card is lost (won't change)
        - INVALID_CARD: Card number invalid (won't change)
        - EXPIRED_CARD: Card expired (won't change)
        - RESTRICTED_CARD: Card restricted (won't change)
        - DO_NOT_HONOR: Hard decline from issuer (won't change)
        - EXCEEDS_LIMIT: Over card limit (won't change quickly)
        - INVALID_AMOUNT: Amount invalid (won't change)
        - INVALID_MERCHANT: Merchant invalid (won't change)
        - ISSUER_DECLINED: Generic hard decline (won't change)
        """
        # Always retry: System/network issues
        if response_code == ResponseCode.TIMEOUT:
            return RetryReason.TIMEOUT
        elif response_code == ResponseCode.ISSUER_UNAVAILABLE:
            return RetryReason.ISSUER_UNAVAILABLE
        elif response_code == ResponseCode.NETWORK_ERROR:
            return RetryReason.NETWORK_ERROR
        elif response_code == ResponseCode.SYSTEM_ERROR:
            return RetryReason.NETWORK_ERROR

        # Sometimes retry: Soft declines that might succeed
        elif response_code == ResponseCode.CONTACT_ISSUER:
            # Only retry once for generic "contact issuer"
            return RetryReason.SOFT_DECLINE

        # Never retry: Hard declines and customer issues
        # INSUFFICIENT_FUNDS - Customer has no money
        # EXCEEDS_LIMIT - Over card limit
        # FRAUD_SUSPECTED - Fraud flag won't clear
        # STOLEN_CARD, LOST_CARD - Card is compromised
        # INVALID_CARD - Card number invalid
        # EXPIRED_CARD - Card expired
        # RESTRICTED_CARD - Card restricted
        # DO_NOT_HONOR - Hard decline
        # INVALID_AMOUNT - Amount issue
        # INVALID_MERCHANT - Merchant issue
        # ISSUER_DECLINED - Generic hard decline
        else:
            return None

    def get_retry_delay_ms(self, attempt_number: int) -> int:
        """
        Get delay before retry attempt.

        Args:
            attempt_number: Current attempt number (1-indexed)

        Returns:
            Delay in milliseconds before next retry

        Delay strategy:
        - After attempt 1 → delay retry_delays_ms[0] (100ms)
        - After attempt 2 → delay retry_delays_ms[1] (500ms)
        - After attempt 3+ → delay retry_delays_ms[2] (1000ms)
        """
        # attempt_number is 1-indexed, so attempt 1 → index 0
        index = attempt_number - 1

        if index < len(self.retry_delays_ms):
            return self.retry_delays_ms[index]
        else:
            # Use last configured delay for any attempts beyond configured
            return self.retry_delays_ms[-1]


# Global retry policy instance
# This is the baseline policy used for all authorizations
DEFAULT_RETRY_POLICY = RetryPolicy(
    max_attempts=3,  # 1 original + 2 retries
    retry_delays_ms=[100, 500, 1000],  # Exponential backoff
)


def is_retriable_response(response_code: ResponseCode) -> bool:
    """
    Quick check if a response code is retriable.

    Args:
        response_code: Response code to check

    Returns:
        True if this code is eligible for retry
    """
    return DEFAULT_RETRY_POLICY._get_retry_reason(response_code) is not None
