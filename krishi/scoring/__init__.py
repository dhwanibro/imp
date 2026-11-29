"""Crop scorers. Importing this package registers every scorer in SCORERS."""
from ..registry import SCORERS  # noqa: F401
from .scorer import CropScorer, ScoringContext  # noqa: F401
from .aggregate import aggregate, best_option, best_per_month  # noqa: F401
from . import rule_based, ml_yield, economic, fao56, income  # noqa: F401  (registration side effect)
