"""
Issuer behavior learning module.

Learns issuer-specific behavior patterns from historical authorization data.
This is domain-driven learning, not black-box ML.
"""

from learning.feature_computation import (
    IssuerFeatures,
    compute_issuer_features,
)
from learning.segmentation import segment_issuer, classify_risk_profile
from learning.profile_learner import IssuerProfileLearner, get_active_profile
from learning.validation import ProfileValidator, ProfileValidationWarning

__all__ = [
    "IssuerFeatures",
    "compute_issuer_features",
    "segment_issuer",
    "classify_risk_profile",
    "IssuerProfileLearner",
    "get_active_profile",
    "ProfileValidator",
    "ProfileValidationWarning",
]
