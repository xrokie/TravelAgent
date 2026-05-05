from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional

import requests
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .assistant import TravelAssistantFuncCall
from .config import settings
from .memory import memory_store
from .tool_registry import get_tool_status

app = FastAPI(title="Travel Assistant API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
_sessions: Dict[str, TravelAssistantFuncCall] = {}


class AuthUser(BaseModel):
    id: str
    name: str
    email: str = ""


class AuthResponse(BaseModel):
    token: str
    user: AuthUser


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str


def _stable_mock_user_id(email: str) -> str:
    return "user-" + str(uuid.uuid5(uuid.NAMESPACE_DNS, email.strip().lower()))


def _mock_auth_user(email: str, name: Optional[str] = None) -> AuthUser:
    user = AuthUser(
        id=_stable_mock_user_id(email),
        name=name or email.split("@")[0],
        email=email,
    )
    memory_store.ensure_user(user.id, user.name, user.email)
    return user


@app.post("/auth/login", response_model=AuthResponse)
def auth_login(payload: LoginRequest) -> AuthResponse:
    user = _mock_auth_user(payload.email)
    return AuthResponse(token="mock-token-" + user.id, user=user)


@app.post("/auth/register", response_model=AuthResponse)
def auth_register(payload: RegisterRequest) -> AuthResponse:
    user = _mock_auth_user(payload.email, name=payload.username)
    return AuthResponse(token="mock-token-" + user.id, user=user)


class SessionCreateRequest(BaseModel):
    user_id: str = "guest"
    title: str = "新的行程对话"
    city: Optional[str] = None
    date_range: Optional[str] = None
    model_id: str = Field(default="qwen3-0_6b_lora_v2_merged")


class ChatRequest(BaseModel):
    session_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str = Field(default="guest")
    user_input: str
    user_name: str = Field(default="用户")
    user_city_id: str = Field(default="101010100")
    travel_date_range: str = Field(default="2025-09-15~2025-10-05")
    start_coordinates: str = Field(default="116.481028,39.989643")
    city: Optional[str] = None
    model_name: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: str
    response: str
    metrics: dict
    tool_trace: List[dict] = []
    memory_hits: List[dict] = []


class MemoryCreateRequest(BaseModel):
    user_id: str = "guest"
    session_id: Optional[str] = None
    category: str = "preference"
    content: str
    metadata: dict = {}


def _session_key(user_id: str, session_id: str) -> str:
    return f"{user_id}:{session_id}"


def _get_or_create_session(payload: ChatRequest) -> TravelAssistantFuncCall:
    key = _session_key(payload.user_id, payload.session_id)
    assistant = _sessions.get(key)
    if assistant is None:
        assistant = TravelAssistantFuncCall(
            model_name=payload.model_name or settings.default_model_name,
            user_name=payload.user_name,
            user_city_id=payload.user_city_id,
            travel_date_range=payload.travel_date_range,
            start_coordinates=payload.start_coordinates,
            user_id=payload.user_id,
            session_id=payload.session_id,
        )
        _sessions[key] = assistant
    return assistant


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "travel-assistant-api", "sessions": len(_sessions)}


@app.get("/health/dependencies")
def dependency_health() -> dict:
    rag_status = "unknown"
    try:
        resp = requests.get(f"{settings.rag_api_url}/health", timeout=2)
        rag_status = "ok" if resp.status_code < 400 else f"http_{resp.status_code}"
    except Exception as exc:
        rag_status = f"unavailable: {exc}"
    return {
        "status": "ok",
        "model": {
            "default_model_name": settings.default_model_name,
            "local_model_path": str(settings.local_model_path),
            "exists": settings.local_model_path.exists(),
            "max_new_tokens": settings.local_model_max_new_tokens,
            "agent_max_rounds": settings.agent_max_rounds,
        },
        "database": {"path": str(settings.database_path), "exists": settings.database_path.exists()},
        "rag": {"url": settings.rag_api_url, "status": rag_status},
        "keys": {
            "dashscope": bool(settings.dashscope_api_key),
            "amap": bool(settings.amap_key),
            "qweather": bool(settings.qweather_api_key),
            "search": bool(settings.search_api_key),
            "search_provider": settings.search_provider,
        },
        "tools": get_tool_status(),
    }


@app.get("/tools/status")
def tools_status() -> dict:
    return {"tools": get_tool_status()}


@app.get("/sessions")
def list_sessions(user_id: str = Query(default="guest")) -> dict:
    memory_store.ensure_user(user_id)
    return {"sessions": memory_store.list_sessions(user_id)}


@app.post("/sessions")
def create_session(payload: SessionCreateRequest) -> dict:
    session_id = str(uuid.uuid4())
    memory_store.ensure_user(payload.user_id)
    memory_store.upsert_session(
        session_id=session_id,
        user_id=payload.user_id,
        title=payload.title,
        city=payload.city,
        date_range=payload.date_range,
        model_id=payload.model_id,
    )
    return {"session_id": session_id}


@app.delete("/sessions/{session_id}")
def delete_session(session_id: str, user_id: str = Query(default="guest")) -> dict:
    memory_store.delete_session(user_id, session_id)
    _sessions.pop(_session_key(user_id, session_id), None)
    return {"status": "ok", "session_id": session_id}


@app.get("/sessions/{session_id}/messages")
def list_messages(session_id: str, user_id: str = Query(default="guest")) -> dict:
    return {"messages": memory_store.list_messages(user_id, session_id)}


@app.get("/sessions/{session_id}/tool-calls")
def list_session_tool_calls(session_id: str, user_id: str = Query(default="guest")) -> dict:
    return {"tool_calls": memory_store.list_tool_calls(user_id, session_id)}


@app.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    if not payload.user_input.strip():
        raise HTTPException(status_code=400, detail="user_input 不能为空")
    memory_store.ensure_user(payload.user_id, payload.user_name)
    memory_store.upsert_session(
        payload.session_id,
        payload.user_id,
        title=payload.city or "新的行程对话",
        city=payload.city,
        date_range=payload.travel_date_range,
        model_id=payload.model_name or settings.default_model_name,
    )
    memory_store.add_message(
        str(uuid.uuid4()),
        payload.session_id,
        payload.user_id,
        "user",
        payload.user_input,
        {"city": payload.city, "travel_date_range": payload.travel_date_range},
    )
    assistant = _get_or_create_session(payload)
    result = assistant.process_user_input(payload.user_input)
    memory_store.add_message(
        str(uuid.uuid4()),
        payload.session_id,
        payload.user_id,
        "assistant",
        result,
        {"metrics": assistant.last_metrics},
    )
    return ChatResponse(
        session_id=payload.session_id,
        response=result,
        metrics=assistant.last_metrics,
        tool_trace=assistant.last_tool_trace,
        memory_hits=assistant.last_memory_hits,
    )


@app.post("/reset")
def reset(session_id: str = "default", user_id: str = "guest") -> dict:
    _sessions.pop(_session_key(user_id, session_id), None)
    return {"status": "ok", "session_id": session_id}


@app.get("/memories")
def list_memories(
    user_id: str = Query(default="guest"),
    session_id: Optional[str] = None,
    category: Optional[str] = None,
) -> dict:
    return {"memories": memory_store.list_memories(user_id, session_id, category)}


@app.post("/memories")
def create_memory(payload: MemoryCreateRequest) -> dict:
    memory_id = memory_store.add_memory(
        payload.user_id,
        payload.content,
        payload.category,
        payload.session_id,
        payload.metadata,
    )
    return {"id": memory_id, "status": "ok"}


@app.delete("/memories/{memory_id}")
def delete_memory(memory_id: int, user_id: str = Query(default="guest")) -> dict:
    memory_store.delete_memory(user_id, memory_id)
    return {"status": "ok", "id": memory_id}


FRONTEND_DIST = settings.project_root / "frontend" / "dist"

if FRONTEND_DIST.exists():
    app.mount(
        "/",
        StaticFiles(directory=str(FRONTEND_DIST), html=True),
        name="frontend",
    )


@app.get("/{full_path:path}", response_model=None)
def serve_spa(full_path: str) -> FileResponse | dict:
    if not FRONTEND_DIST.exists():
        return {"detail": "frontend not built"}
    index_file = FRONTEND_DIST / "index.html"
    return FileResponse(index_file)
