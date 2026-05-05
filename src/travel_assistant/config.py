from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAG_ROOT = PROJECT_ROOT / "rag-system"
SFT_ROOT = PROJECT_ROOT / "SFT"
DATA_ROOT = PROJECT_ROOT / "data"


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name, default)
    return value.strip() if isinstance(value, str) else value


def _env_bool(name: str, default: bool) -> bool:
    raw = _env(name, "1" if default else "0").lower()
    return raw in {"1", "true", "yes", "on"}


def _resolve_local_model_path() -> Path:
    configured = _env("TRAVEL_ASSISTANT_LOCAL_MODEL_PATH", "")
    if configured:
        return Path(configured)

    default_dir = SFT_ROOT / "qwen3-0_6b_lora_v2_merged"
    if default_dir.exists():
        return default_dir

    candidates = sorted(
        path
        for path in SFT_ROOT.glob("qwen3-0_6b_lora_v2_merged*")
        if path.is_dir() and (path / "config.json").exists()
    )
    if candidates:
        return candidates[0]

    return default_dir


def resolve_local_model_path(model_name: str | None = None) -> Path:
    if not model_name:
        return settings.local_model_path

    candidate = Path(model_name).expanduser()
    if candidate.exists() and candidate.is_dir() and (candidate / "config.json").exists():
        return candidate

    direct_dir = SFT_ROOT / model_name
    if direct_dir.exists() and direct_dir.is_dir() and (direct_dir / "config.json").exists():
        return direct_dir

    normalized = model_name.strip().lower().replace("_", "-")
    alias_map = {
        "qwen3-local": settings.local_model_path,
        "qwen-plus": settings.local_model_path,
        "qwen-32b": settings.local_model_path,
        "qwen-14b": settings.local_model_path,
        "deepseek-v3": settings.local_model_path,
        "deepseek-r1": settings.local_model_path,
        "glm-4.5": settings.local_model_path,
        "qwen3-0.6b-lora-v2-merged": settings.local_model_path,
        "qwen3-0-6b-lora-v2-merged": settings.local_model_path,
    }
    return alias_map.get(normalized, settings.local_model_path)


@dataclass(frozen=True)
class Settings:
    project_root: Path = PROJECT_ROOT
    rag_root: Path = RAG_ROOT
    sft_root: Path = SFT_ROOT
    data_root: Path = DATA_ROOT
    default_model_name: str = _env("TRAVEL_ASSISTANT_MODEL_NAME", "qwen3-local")
    dashscope_api_key: str = _env("DASHSCOPE_API_KEY", "")
    dashscope_base_url: str = _env(
        "TRAVEL_ASSISTANT_BASE_URL",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
    )
    rag_api_url: str = _env("RAG_API_URL", "http://127.0.0.1:8010")
    amap_key: str = _env("AMAP_KEY", "")
    qweather_api_key: str = _env("QWEATHER_API_KEY", "")
    search_api_key: str = _env("SEARCH_API_KEY", "")
    search_provider: str = _env("SEARCH_PROVIDER", "tavily")
    search_api_url: str = _env("SEARCH_API_URL", "")
    database_path: Path = Path(_env("TRAVEL_ASSISTANT_DB_PATH", str(DATA_ROOT / "travel_assistant.db")))
    local_model_path: Path = _resolve_local_model_path()
    local_model_device: str = _env("TRAVEL_ASSISTANT_LOCAL_MODEL_DEVICE", "")
    local_model_max_new_tokens: int = int(_env("TRAVEL_ASSISTANT_LOCAL_MODEL_MAX_NEW_TOKENS", "512"))
    local_model_local_files_only: bool = _env_bool("TRAVEL_ASSISTANT_LOCAL_FILES_ONLY", True)
    local_model_device_map_auto: bool = _env_bool("TRAVEL_ASSISTANT_LOCAL_DEVICE_MAP_AUTO", True)
    agent_max_rounds: int = int(_env("TRAVEL_ASSISTANT_AGENT_MAX_ROUNDS", "5"))
    memory_top_k: int = int(_env("TRAVEL_ASSISTANT_MEMORY_TOP_K", "5"))

    @property
    def rag_milvus_uri(self) -> str:
        return _env("MILVUS_URI", str(self.rag_root / "milvus.db"))


settings = Settings()
