from __future__ import annotations

from typing import Dict, Optional

from fastapi import FastAPI
from pydantic import BaseModel, Field

from .assistant import TravelAssistantFuncCall

from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path

app = FastAPI(title="Travel Assistant API", version="0.1.0")
_sessions: Dict[str, TravelAssistantFuncCall] = {}


class ChatRequest(BaseModel):
    session_id: str = Field(default="default")
    user_input: str
    user_name: str = Field(default="用户")
    user_city_id: str = Field(default="101010100")
    travel_date_range: str = Field(default="2025-09-15~2025-10-05")
    start_coordinates: str = Field(default="116.481028,39.989643")
    model_name: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: str
    response: str
    metrics: dict


def _get_or_create_session(payload: ChatRequest) -> TravelAssistantFuncCall:
    assistant = _sessions.get(payload.session_id)
    if assistant is None:
        assistant = TravelAssistantFuncCall(model_name=payload.model_name or "qwen-plus", user_name=payload.user_name, user_city_id=payload.user_city_id, travel_date_range=payload.travel_date_range, start_coordinates=payload.start_coordinates)
        _sessions[payload.session_id] = assistant
    return assistant


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "travel-assistant-api", "sessions": len(_sessions)}


@app.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    assistant = _get_or_create_session(payload)
    result = assistant.process_user_input(payload.user_input)
    return ChatResponse(session_id=payload.session_id, response=result, metrics=assistant.last_metrics)


@app.post("/reset")
def reset(session_id: str = "default") -> dict:
    _sessions.pop(session_id, None)
    return {"status": "ok", "session_id": session_id}


FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

if FRONTEND_DIST.exists():
    app.mount(
        "/",
        StaticFiles(directory=str(FRONTEND_DIST), html=True),
        name="frontend",
    )


@app.get("/{full_path:path}")
def serve_spa(full_path: str) -> FileResponse | dict:
    if not FRONTEND_DIST.exists():
        return {"detail": "frontend not built"}
    index_file = FRONTEND_DIST / "index.html"
    return FileResponse(index_file)
