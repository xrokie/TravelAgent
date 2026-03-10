#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from travel_assistant.assistant import TravelAssistantFuncCall
from travel_assistant.cli import main

__all__ = ["TravelAssistantFuncCall", "main"]


if __name__ == "__main__":
    main()
