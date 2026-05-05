#!/usr/bin/env python3
from pathlib import Path
import logging
import sys

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)

import uvicorn
from travel_assistant.api import app


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8008)
