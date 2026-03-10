from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from travel_assistant.llm import LLMManager, call_llm, get_model_list, llm_manager

__all__ = ["LLMManager", "call_llm", "get_model_list", "llm_manager"]
