from __future__ import annotations

import json
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .config import settings


@dataclass
class MemoryHit:
    id: int
    category: str
    content: str
    score: float
    metadata: Dict[str, Any]


class MemoryStore:
    """SQLite-backed session, message, tool log, and lightweight memory store."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or settings.database_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                create table if not exists users (
                    id text primary key,
                    name text not null,
                    email text,
                    created_at real not null
                );

                create table if not exists sessions (
                    id text primary key,
                    user_id text not null,
                    title text not null,
                    city text,
                    date_range text,
                    model_id text not null,
                    created_at real not null,
                    updated_at real not null
                );

                create table if not exists messages (
                    id text primary key,
                    session_id text not null,
                    user_id text not null,
                    role text not null,
                    content text not null,
                    created_at real not null,
                    metadata_json text not null default '{}'
                );

                create table if not exists tool_calls (
                    id text primary key,
                    session_id text not null,
                    user_id text not null,
                    tool_name text not null,
                    arguments_json text not null,
                    status text not null,
                    latency_ms real not null,
                    result_preview text not null,
                    error text,
                    created_at real not null
                );

                create table if not exists memory_items (
                    id integer primary key autoincrement,
                    user_id text not null,
                    session_id text,
                    category text not null,
                    content text not null,
                    metadata_json text not null default '{}',
                    created_at real not null,
                    updated_at real not null
                );

                create table if not exists run_logs (
                    id integer primary key autoincrement,
                    session_id text not null,
                    user_id text not null,
                    event_type text not null,
                    payload_json text not null,
                    created_at real not null
                );

                create index if not exists idx_sessions_user on sessions(user_id, updated_at desc);
                create index if not exists idx_messages_session on messages(session_id, created_at);
                create index if not exists idx_memory_scope on memory_items(user_id, session_id, category);
                """
            )

    def ensure_user(self, user_id: str, name: str = "用户", email: str = "") -> None:
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                """
                insert into users(id, name, email, created_at)
                values(?, ?, ?, ?)
                on conflict(id) do update set name=excluded.name, email=excluded.email
                """,
                (user_id, name or "用户", email or "", now),
            )

    def upsert_session(
        self,
        session_id: str,
        user_id: str,
        title: str = "新的行程对话",
        city: str | None = None,
        date_range: str | None = None,
        model_id: str = "qwen3-local",
    ) -> None:
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                """
                insert into sessions(id, user_id, title, city, date_range, model_id, created_at, updated_at)
                values(?, ?, ?, ?, ?, ?, ?, ?)
                on conflict(id) do update set
                    title=coalesce(excluded.title, sessions.title),
                    city=excluded.city,
                    date_range=excluded.date_range,
                    model_id=excluded.model_id,
                    updated_at=excluded.updated_at
                """,
                (session_id, user_id, title, city, date_range, model_id, now, now),
            )

    def list_sessions(self, user_id: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                select s.*, (
                    select count(*) from messages m where m.session_id = s.id
                ) as message_count
                from sessions s
                where s.user_id = ?
                order by s.updated_at desc
                """,
                (user_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def delete_session(self, user_id: str, session_id: str) -> None:
        with self._connect() as conn:
            conn.execute("delete from sessions where user_id = ? and id = ?", (user_id, session_id))
            conn.execute("delete from messages where user_id = ? and session_id = ?", (user_id, session_id))
            conn.execute("delete from tool_calls where user_id = ? and session_id = ?", (user_id, session_id))

    def add_message(
        self,
        message_id: str,
        session_id: str,
        user_id: str,
        role: str,
        content: str,
        metadata: Dict[str, Any] | None = None,
    ) -> None:
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                """
                insert or replace into messages(id, session_id, user_id, role, content, created_at, metadata_json)
                values(?, ?, ?, ?, ?, ?, ?)
                """,
                (message_id, session_id, user_id, role, content, now, json.dumps(metadata or {}, ensure_ascii=False)),
            )
            conn.execute("update sessions set updated_at = ? where id = ? and user_id = ?", (now, session_id, user_id))

    def list_messages(self, user_id: str, session_id: str, limit: int = 200) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                select * from messages
                where user_id = ? and session_id = ?
                order by created_at asc
                limit ?
                """,
                (user_id, session_id, limit),
            ).fetchall()
        return [self._decode_row(row) for row in rows]

    def recent_messages_for_prompt(self, user_id: str, session_id: str, limit: int = 20) -> List[Dict[str, str]]:
        messages = self.list_messages(user_id, session_id, limit=500)
        recent = messages[-limit:]
        return [{"role": item["role"], "content": item["content"]} for item in recent if item["role"] in {"user", "assistant"}]

    def add_tool_call(
        self,
        call_id: str,
        session_id: str,
        user_id: str,
        tool_name: str,
        arguments: Dict[str, Any],
        status: str,
        latency_ms: float,
        result_preview: str,
        error: str | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                insert or replace into tool_calls(
                    id, session_id, user_id, tool_name, arguments_json, status,
                    latency_ms, result_preview, error, created_at
                )
                values(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    call_id,
                    session_id,
                    user_id,
                    tool_name,
                    json.dumps(arguments, ensure_ascii=False, sort_keys=True),
                    status,
                    latency_ms,
                    result_preview,
                    error,
                    time.time(),
                ),
            )

    def list_tool_calls(self, user_id: str, session_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                select * from tool_calls
                where user_id = ? and session_id = ?
                order by created_at desc
                limit ?
                """,
                (user_id, session_id, limit),
            ).fetchall()
        return [self._decode_row(row) for row in rows]

    def add_memory(
        self,
        user_id: str,
        content: str,
        category: str = "preference",
        session_id: str | None = None,
        metadata: Dict[str, Any] | None = None,
    ) -> int:
        now = time.time()
        normalized = " ".join(content.split())
        if not normalized:
            return 0
        with self._connect() as conn:
            existing = conn.execute(
                """
                select id from memory_items
                where user_id = ? and coalesce(session_id, '') = coalesce(?, '') and category = ? and content = ?
                """,
                (user_id, session_id, category, normalized),
            ).fetchone()
            if existing:
                conn.execute("update memory_items set updated_at = ? where id = ?", (now, existing["id"]))
                return int(existing["id"])
            cur = conn.execute(
                """
                insert into memory_items(user_id, session_id, category, content, metadata_json, created_at, updated_at)
                values(?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, session_id, category, normalized, json.dumps(metadata or {}, ensure_ascii=False), now, now),
            )
            return int(cur.lastrowid)

    def search_memories(
        self,
        user_id: str,
        query: str,
        session_id: str | None = None,
        top_k: int | None = None,
    ) -> List[MemoryHit]:
        top_k = top_k or settings.memory_top_k
        query_terms = self._tokenize(query)
        with self._connect() as conn:
            rows = conn.execute(
                """
                select * from memory_items
                where user_id = ? and (session_id is null or session_id = ?)
                order by updated_at desc
                limit 200
                """,
                (user_id, session_id),
            ).fetchall()
        hits: List[MemoryHit] = []
        for row in rows:
            content = row["content"]
            terms = self._tokenize(content)
            overlap = len(query_terms & terms)
            recency = min(1.0, max(0.0, (row["updated_at"] or row["created_at"]) / max(time.time(), 1)))
            score = float(overlap) + (0.1 if row["session_id"] == session_id else 0.0) + recency * 0.01
            if overlap or row["category"] in {"preference", "profile"}:
                hits.append(
                    MemoryHit(
                        id=int(row["id"]),
                        category=row["category"],
                        content=content,
                        score=score,
                        metadata=json.loads(row["metadata_json"] or "{}"),
                    )
                )
        hits.sort(key=lambda item: item.score, reverse=True)
        return hits[:top_k]

    def list_memories(
        self,
        user_id: str,
        session_id: str | None = None,
        category: str | None = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        clauses = ["user_id = ?"]
        params: List[Any] = [user_id]
        if session_id:
            clauses.append("(session_id = ? or session_id is null)")
            params.append(session_id)
        if category:
            clauses.append("category = ?")
            params.append(category)
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"select * from memory_items where {' and '.join(clauses)} order by updated_at desc limit ?",
                params,
            ).fetchall()
        return [self._decode_row(row) for row in rows]

    def delete_memory(self, user_id: str, memory_id: int) -> None:
        with self._connect() as conn:
            conn.execute("delete from memory_items where user_id = ? and id = ?", (user_id, memory_id))

    def extract_memories_from_turn(self, user_id: str, session_id: str, user_text: str, assistant_text: str) -> List[int]:
        created: List[int] = []
        text = user_text.strip()
        preference_patterns = [
            r"(?:我|我们)(?:喜欢|偏好|想要|希望|更喜欢)([^。！？\n]{2,40})",
            r"(?:预算|人均|价格)(?:是|在|大概|约)?([^。！？\n]{2,30})",
            r"(?:从|出发地是|起点是)([^，。！？\n]{2,20})(?:出发|走|去)?",
        ]
        for pattern in preference_patterns:
            for match in re.finditer(pattern, text):
                content = match.group(0).strip("，。！？ ")
                created.append(self.add_memory(user_id, content, "preference", None, {"source": "auto_extract"}))
        destination_match = re.search(r"(?:去|到|游玩|旅行|旅游)([^，。！？\n]{2,20})", text)
        if destination_match:
            created.append(
                self.add_memory(
                    user_id,
                    f"最近关注目的地：{destination_match.group(1).strip()}",
                    "session",
                    session_id,
                    {"source": "auto_extract"},
                )
            )
        self.log_event(session_id, user_id, "memory_extract", {"created_ids": [mid for mid in created if mid]})
        return [mid for mid in created if mid]

    def log_event(self, session_id: str, user_id: str, event_type: str, payload: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "insert into run_logs(session_id, user_id, event_type, payload_json, created_at) values(?, ?, ?, ?, ?)",
                (session_id, user_id, event_type, json.dumps(payload, ensure_ascii=False), time.time()),
            )

    def _decode_row(self, row: sqlite3.Row) -> Dict[str, Any]:
        data = dict(row)
        for key in list(data.keys()):
            if key.endswith("_json"):
                target = key[: -len("_json")]
                try:
                    data[target] = json.loads(data[key] or "{}")
                except Exception:
                    data[target] = {}
                del data[key]
        return data

    def _tokenize(self, text: str) -> set[str]:
        chunks = re.findall(r"[\u4e00-\u9fff]{1,4}|[A-Za-z0-9_]+", text.lower())
        terms: set[str] = set()
        for chunk in chunks:
            terms.add(chunk)
            if re.match(r"^[\u4e00-\u9fff]+$", chunk) and len(chunk) > 2:
                terms.update(chunk[i : i + 2] for i in range(len(chunk) - 1))
        return terms


memory_store = MemoryStore()
