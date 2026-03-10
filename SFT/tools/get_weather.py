from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from travel_assistant.tools.weather import get_weather_by_date, get_weather_by_date_range

__all__ = ["get_weather_by_date", "get_weather_by_date_range"]
