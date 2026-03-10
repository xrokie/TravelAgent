from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAG_ROOT = PROJECT_ROOT / "rag-system"
SFT_ROOT = PROJECT_ROOT / "SFT"


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name, default)
    return value.strip() if isinstance(value, str) else value


def _env_bool(name: str, default: bool) -> bool:
    raw = _env(name, "1" if default else "0").lower()
    return raw in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    project_root: Path = PROJECT_ROOT
    rag_root: Path = RAG_ROOT
    sft_root: Path = SFT_ROOT
    default_model_name: str = _env("TRAVEL_ASSISTANT_MODEL_NAME", "qwen3-local")
    dashscope_api_key: str = _env("DASHSCOPE_API_KEY", "sk-1fbb0a161e044313b4e60d0b0324bea2")
    dashscope_base_url: str = _env(
        "TRAVEL_ASSISTANT_BASE_URL",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
    )
    rag_api_url: str = _env("RAG_API_URL", "http://127.0.0.1:8010")
    amap_key: str = _env("AMAP_KEY", "3645930a50542b9ab4cc19eb36b1d9aa")
    qweather_api_key: str = _env("QWEATHER_API_KEY", "")
    local_model_path: Path = Path(
        _env(
            "TRAVEL_ASSISTANT_LOCAL_MODEL_PATH",
            str(SFT_ROOT / "qwen3-0_6b_lora_v2_merged"),
        )
    )
    local_model_device: str = _env("TRAVEL_ASSISTANT_LOCAL_MODEL_DEVICE", "")
    local_model_max_new_tokens: int = int(_env("TRAVEL_ASSISTANT_LOCAL_MODEL_MAX_NEW_TOKENS", "512"))
    local_model_local_files_only: bool = _env_bool("TRAVEL_ASSISTANT_LOCAL_FILES_ONLY", True)
    local_model_device_map_auto: bool = _env_bool("TRAVEL_ASSISTANT_LOCAL_DEVICE_MAP_AUTO", True)

    @property
    def rag_milvus_uri(self) -> str:
        return _env("MILVUS_URI", str(self.rag_root / "milvus.db"))


settings = Settings()
