#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, List

import requests

from .config import resolve_local_model_path, settings
from .local_model import (
    extract_tool_calls,
    get_local_model_runner,
    sanitize_assistant_text,
    strip_tool_call_blocks,
)
from .memory import MemoryHit, memory_store
from .tool_registry import execute_tool, get_tool_schemas

logger = logging.getLogger(__name__)


class TravelAssistantFuncCall:
    """Bounded-loop travel agent backed by the local Qwen model."""

    def __init__(
        self,
        model_name: str = settings.default_model_name,
        user_name: str = "用户",
        user_city_id: str = "101010100",
        travel_date_range: str = "2025-09-15~2025-10-05",
        start_coordinates: str = "116.481028,39.989643",
        rag_api_url: str | None = None,
        user_id: str = "guest",
        session_id: str = "default",
    ) -> None:
        self.model_name = model_name
        self.user_id = user_id
        self.session_id = session_id
        self.conversation_history: List[Dict[str, str]] = []
        self.rag_api_url = rag_api_url or settings.rag_api_url
        self.last_metrics: Dict[str, Any] = {}
        self.last_tool_trace: List[Dict[str, Any]] = []
        self.last_memory_hits: List[Dict[str, Any]] = []
        self.model_path = resolve_local_model_path(model_name)
        self.model_runner = get_local_model_runner(str(self.model_path))
        self.user_info = {
            "name": user_name,
            "city_id": user_city_id,
            "travel_date_range": travel_date_range,
            "start_coordinates": start_coordinates,
            "current_date": self._get_current_date(),
        }
        self._parse_travel_dates()
        self.tools = get_tool_schemas()
        self.local_http = requests.Session()
        self.local_http.trust_env = False

    def _get_current_date(self) -> str:
        from datetime import datetime

        return datetime.now().strftime("%Y-%m-%d")

    def _parse_travel_dates(self) -> None:
        try:
            if "~" in self.user_info["travel_date_range"]:
                start_str, end_str = self.user_info["travel_date_range"].split("~")
                self.user_info["travel_start_date"] = start_str.strip()
                self.user_info["travel_end_date"] = end_str.strip()
            else:
                self.user_info["travel_start_date"] = self.user_info["travel_date_range"]
                self.user_info["travel_end_date"] = self.user_info["travel_date_range"]
        except Exception as exc:
            logger.warning("解析出发日期出错: %s", exc)
            self.user_info["travel_start_date"] = "2025-09-15"
            self.user_info["travel_end_date"] = "2025-10-05"

    def add_to_history(self, role: str, content: str) -> None:
        self.conversation_history.append({"role": role, "content": content})
        if len(self.conversation_history) > 20:
            self.conversation_history = self.conversation_history[-20:]

    def _should_continue_tool_chain(self, function_name: str, result: str) -> bool:
        if function_name == "recommend_hotels":
            return "酒店" in result and ("位置" in result or "价格" in result)
        if function_name in {"search_travel_guide", "web_search_travel"}:
            return not ("未找到" in result or "不可用" in result or len(result.strip()) < 50)
        return False

    def _build_system_prompt(self, memory_hits: List[MemoryHit] | None = None) -> str:
        memory_lines = ""
        if memory_hits:
            memory_lines = "\n\n可用记忆（仅在相关时使用，不要泄露记忆系统细节）：\n" + "\n".join(
                f"- [{hit.category}] {hit.content}" for hit in memory_hits
            )
        return f"""
你是一个专业的旅行助手。请严格围绕旅行场景回答，并按 bounded agent loop 工作：

1. 旅行规划：优先调用 `search_travel_guide`，必要时调用 `get_weather_info`。
2. 路线导航：优先调用 `query_route`。
3. 酒店相关：先调用 `recommend_hotels`，再按需要调用 `get_hotel_reviews`。
4. 需要近期信息、开放时间、避坑提醒、政策变化或本地知识库不足时，调用 `web_search_travel`。
5. 信息不足时先追问，不要猜测；非旅行相关问题礼貌拒绝。
6. 不要重复调用完全相同参数的工具；工具结果足够后直接总结最终答案。
7. 酒店推荐/评价若来自生成式工具，必须提醒用户核验真实价格、房态和评论来源。

用户信息：
- 用户名: {self.user_info['name']}
- 当前城市ID: {self.user_info['city_id']}
- 出发日期: {self.user_info['travel_date_range']}
- 起点坐标: {self.user_info['start_coordinates']}
{memory_lines}
""".strip()

    def _preview_text(self, text: str, limit: int = 160) -> str:
        compact = " ".join(str(text).split())
        if len(compact) <= limit:
            return compact
        return compact[:limit] + "..."

    def _tool_context(self) -> Dict[str, Any]:
        return {
            "user_info": self.user_info,
            "rag_api_url": self.rag_api_url,
            "local_http": self.local_http,
        }

    def _generate_direct_answer(self, messages: List[Dict[str, Any]]) -> tuple[str, float]:
        direct_messages = list(messages)
        direct_messages.append(
            {
                "role": "user",
                "content": (
                    "工具结果已经提供完成。不要再次调用任何工具。"
                    "请直接基于现有上下文回答用户，优先提炼对当前问题最有用的信息。"
                ),
            }
        )
        direct_text, latency_ms = self.model_runner.generate(direct_messages, tools=None)
        return sanitize_assistant_text(direct_text), latency_ms

    def _record_final_metrics(
        self,
        t_start: float,
        first_round_latency_ms: float,
        followup_latency_ms: float,
        final_round_latency_ms: float,
        tool_calls_metrics: List[Dict[str, Any]],
        extra: Dict[str, Any] | None = None,
    ) -> None:
        self.last_metrics = {
            "total_latency_ms": (time.time() - t_start) * 1000.0,
            "first_api_latency_ms": first_round_latency_ms,
            "second_api_latency_ms": followup_latency_ms,
            "final_api_latency_ms": final_round_latency_ms,
            "tool_calls": tool_calls_metrics,
            "tool_trace": self.last_tool_trace,
            "memory_hits": self.last_memory_hits,
            "model_name": self.model_name,
            "model_path": str(self.model_path),
            "agent_max_rounds": settings.agent_max_rounds,
        }
        if extra:
            self.last_metrics.update(extra)

    def process_user_input(self, user_input: str) -> str:
        t_start = time.time()
        self.last_metrics = {}
        self.last_tool_trace = []
        self.last_memory_hits = []

        memory_hits = memory_store.search_memories(self.user_id, user_input, self.session_id)
        self.last_memory_hits = [
            {"id": hit.id, "category": hit.category, "content": hit.content, "score": hit.score}
            for hit in memory_hits
        ]
        self.conversation_history = memory_store.recent_messages_for_prompt(self.user_id, self.session_id, limit=20)
        self.add_to_history("user", user_input)
        messages: List[Dict[str, Any]] = [{"role": "system", "content": self._build_system_prompt(memory_hits)}]
        messages.extend(self.conversation_history)

        try:
            seen_tools = set()
            first_round_latency_ms = 0.0
            followup_latency_ms = 0.0
            final_round_latency_ms = 0.0
            tool_calls_metrics: List[Dict[str, Any]] = []
            logger.info(
                "[session=%s user=%s] user_input=%s model=%s model_path=%s",
                self.session_id,
                self.user_id,
                self._preview_text(user_input),
                self.model_name,
                self.model_path,
            )

            for round_index in range(settings.agent_max_rounds):
                assistant_text, latency_ms = self.model_runner.generate(messages, tools=self.tools)
                assistant_content = sanitize_assistant_text(strip_tool_call_blocks(assistant_text))
                parsed_tool_calls = extract_tool_calls(assistant_text)
                logger.info(
                    "[session=%s] round=%s latency_ms=%.2f parsed_tool_calls=%s raw_preview=%s",
                    self.session_id,
                    round_index + 1,
                    latency_ms,
                    len(parsed_tool_calls),
                    self._preview_text(assistant_text),
                )

                if round_index == 0:
                    first_round_latency_ms = latency_ms
                elif parsed_tool_calls:
                    followup_latency_ms += latency_ms
                else:
                    final_round_latency_ms = latency_ms

                if not parsed_tool_calls:
                    content = assistant_content or sanitize_assistant_text(assistant_text)
                    if not content:
                        content = "抱歉，我暂时无法生成有效回复。"
                    self.add_to_history("assistant", content)
                    memory_store.extract_memories_from_turn(self.user_id, self.session_id, user_input, content)
                    self._record_final_metrics(
                        t_start,
                        first_round_latency_ms,
                        followup_latency_ms,
                        final_round_latency_ms,
                        tool_calls_metrics,
                    )
                    return content

                assistant_message = {
                    "role": "assistant",
                    "content": assistant_content,
                    "tool_calls": [],
                }
                had_new_tool = False
                pending_tool_results = []

                for tool_index, tool_call in enumerate(parsed_tool_calls):
                    function_name = tool_call["name"]
                    arguments = tool_call.get("arguments", {}) or {}
                    if not isinstance(arguments, dict):
                        arguments = {}
                    tool_key = (
                        function_name,
                        json.dumps(arguments, ensure_ascii=False, sort_keys=True),
                    )
                    if tool_key in seen_tools:
                        logger.warning(
                            "[session=%s] round=%s skip_duplicate_tool=%s arguments=%s",
                            self.session_id,
                            round_index + 1,
                            function_name,
                            json.dumps(arguments, ensure_ascii=False),
                        )
                        continue

                    seen_tools.add(tool_key)
                    had_new_tool = True
                    tool_call_id = f"call_{round_index}_{tool_index}_{int(time.time() * 1000)}"
                    assistant_message["tool_calls"].append(
                        {
                            "id": tool_call_id,
                            "type": "function",
                            "function": {
                                "name": function_name,
                                "arguments": json.dumps(arguments, ensure_ascii=False),
                            },
                        }
                    )

                    result_payload = execute_tool(function_name, arguments, self._tool_context())
                    result = result_payload["content"]
                    trace_item = {
                        "id": tool_call_id,
                        "round": round_index + 1,
                        "name": function_name,
                        "arguments": arguments,
                        "status": result_payload["status"],
                        "latency_ms": result_payload["latency_ms"],
                        "result_preview": self._preview_text(result, 240),
                        "error": result_payload.get("error"),
                    }
                    self.last_tool_trace.append(trace_item)
                    memory_store.add_tool_call(
                        tool_call_id,
                        self.session_id,
                        self.user_id,
                        function_name,
                        arguments,
                        result_payload["status"],
                        result_payload["latency_ms"],
                        self._preview_text(result, 500),
                        result_payload.get("error"),
                    )
                    pending_tool_results.append((tool_call_id, result))
                    tool_calls_metrics.append(
                        {
                            "name": function_name,
                            "status": result_payload["status"],
                            "latency_ms": result_payload["latency_ms"],
                            "should_continue_chain": self._should_continue_tool_chain(function_name, result),
                        }
                    )

                if not had_new_tool:
                    fallback_content, forced_latency_ms = self._generate_direct_answer(messages)
                    if not fallback_content:
                        fallback_content = (
                            assistant_content
                            or sanitize_assistant_text(strip_tool_call_blocks(assistant_text))
                            or "抱歉，我在本地推理时陷入了重复工具调用。"
                        )
                    final_round_latency_ms += forced_latency_ms
                    self.add_to_history("assistant", fallback_content.strip())
                    memory_store.extract_memories_from_turn(
                        self.user_id,
                        self.session_id,
                        user_input,
                        fallback_content.strip(),
                    )
                    self._record_final_metrics(
                        t_start,
                        first_round_latency_ms,
                        followup_latency_ms,
                        final_round_latency_ms,
                        tool_calls_metrics,
                        {"error": "重复工具调用被提前终止"},
                    )
                    return fallback_content.strip()

                messages.append(assistant_message)
                for tool_call_id, result in pending_tool_results:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tool_call_id,
                            "content": result,
                        }
                    )

            final_text, final_latency_ms = self.model_runner.generate(messages, tools=None)
            final_round_latency_ms += final_latency_ms
            final_content = (
                sanitize_assistant_text(strip_tool_call_blocks(final_text))
                or sanitize_assistant_text(final_text)
                or "抱歉，我未能在限定轮次内完成推理。"
            )
            self.add_to_history("assistant", final_content)
            memory_store.extract_memories_from_turn(self.user_id, self.session_id, user_input, final_content)
            self._record_final_metrics(
                t_start,
                first_round_latency_ms,
                followup_latency_ms,
                final_round_latency_ms,
                tool_calls_metrics,
                {"warning": "达到最大工具轮次后返回最终生成结果"},
            )
            return final_content
        except Exception as exc:
            error_msg = f"处理请求时出错: {exc}"
            logger.exception("[session=%s] process_user_input_failed", self.session_id)
            self.add_to_history("assistant", error_msg)
            self.last_metrics = {
                "total_latency_ms": (time.time() - t_start) * 1000.0,
                "first_api_latency_ms": 0.0,
                "second_api_latency_ms": 0.0,
                "final_api_latency_ms": 0.0,
                "tool_calls": [],
                "tool_trace": self.last_tool_trace,
                "memory_hits": self.last_memory_hits,
                "error": str(exc),
                "model_name": self.model_name,
                "model_path": str(self.model_path),
            }
            return error_msg
