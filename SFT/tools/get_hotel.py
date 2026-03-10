from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from travel_assistant.tools.hotel import get_hotel_recommendations, get_hotel_reviews

__all__ = ["get_hotel_recommendations", "get_hotel_reviews"]
