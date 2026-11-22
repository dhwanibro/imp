"""Crop-scorer interface.

A scorer takes ONE forecast table (monthly weather) and returns one row per
(crop, sowing month) with at least these columns:

    crop, sow, harvest, season_rain_mm, water_need_mm, water_ok, temp_score,
    grown_in, yield_prior, score, feasible

`feasible` is the hard validation (rule-based water + temperature) and `score` the ranking
value. Uncertainty handling (many forecast samples -> probabilities) lives in aggregate.py,
so scorers never need to know whether the forecast is deterministic or an ensemble member.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd


@dataclass
class ScoringContext:
    crops: pd.DataFrame        # ideal-condition table (fake or real)
    df: pd.DataFrame           # the cleaned dataset (for yield priors / ML training)
    state: str
    district: str
    precip_mode: str           # unit of the dataset's precipitation column
    irrigation_mm: float       # irrigation water assumed available per crop season
    msp: pd.DataFrame | None = None   # MSP table from krishi/msp.py (economic scorer only)


class CropScorer(ABC):
    name = "base"

    @abstractmethod
    def fit(self, ctx: ScoringContext) -> "CropScorer":
        ...

    @abstractmethod
    def evaluate(self, forecast: pd.DataFrame) -> pd.DataFrame:
        ...
