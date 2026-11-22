"""Precipitation unit conversions between the dataset's unit and mm per month."""
from __future__ import annotations

from .config import DAYS_PER_MONTH, SEASON_MONTHS


def precip_to_monthly(x, season: str, mode: str):
    """Dataset-unit precipitation -> mm per month."""
    if mode == "mm_day":
        return x * DAYS_PER_MONTH
    if mode == "mm_season":
        return x / len(SEASON_MONTHS[season])
    return x  # mm_month


def monthly_to_precip(x, season: str, mode: str):
    """mm per month -> dataset-unit precipitation (inverse of precip_to_monthly)."""
    if mode == "mm_day":
        return x / DAYS_PER_MONTH
    if mode == "mm_season":
        return x * len(SEASON_MONTHS[season])
    return x
