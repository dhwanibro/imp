"""Shared constants. Edit the season mappings here if your team uses other windows."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "output"
MSP_FILE = ROOT / "IMP MSP Datasheet.xlsx"      # default MSP datasheet (see krishi/msp.py)

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# Weather variables forecast by every weather model (dataset column names).
WEATHER_VARS = ["temperature", "precipitation", "humidity", "wind_speed"]
# Column names used in forecast tables.
FORECAST_COLS = {"temperature": "temp_c", "precipitation": "rain_mm",
                 "humidity": "humidity_pct", "wind_speed": "wind_speed"}

DAYS_PER_MONTH = 30.4

# Months each season covers (turns seasonal values into monthly weather).
SEASON_MONTHS = {
    "kharif": [6, 7, 8, 9, 10],
    "rabi": [11, 12, 1, 2, 3],
    "summer": [3, 4, 5, 6],
    "autumn": [9, 10, 11],
    "winter": [12, 1, 2],
    "whole year": list(range(1, 13)),
}
# Months in which a crop of that season is normally SOWN.
SEASON_SOW = {
    "kharif": [6, 7, 8],
    "rabi": [10, 11, 12],
    "summer": [2, 3, 4],
    "autumn": [8, 9, 10],
    "winter": [11, 12, 1],
    "whole year": list(range(1, 13)),
}
