"""Weather models. Importing this package registers every model in WEATHER_MODELS."""
from ..registry import WEATHER_MODELS  # noqa: F401
from .forecaster import (SeasonalForecaster, Trend, WeatherContext, backtest,  # noqa: F401
                         bounded, fit_trends)
from . import linear_trend, ar_trend, bootstrap  # noqa: F401  (registration side effect)
