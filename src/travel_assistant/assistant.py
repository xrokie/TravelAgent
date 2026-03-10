#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import json
import time
from typing import Any, Dict, List

import requests

from .config import settings
from .local_model import extract_tool_calls, get_local_model_runner, strip_tool_call_blocks
from .tools.hotel import get_hotel_recommendations, get_hotel_reviews
from .tools.route import geocode, query_routes
from .tools.weather import get_weather_by_date_range


class TravelAssistantFuncCall:
    """基于 Function Call 的旅行助手。"""

    def __init__(
        self,
        model_name: str = settings.default_model_name,
        user_name: str = "用户",
        user_city_id: str = "101010100",
        travel_date_range: str = "2025-09-15~2025-10-05",
        start_coordinates: str = "116.481028,39.989643",
        rag_api_url: str | None = None,
    ) -> None:
        self.model_name = model_name
        self.conversation_history: List[Dict[str, str]] = []
        self.rag_api_url = rag_api_url or settings.rag_api_url
        self.last_metrics: Dict[str, Any] = {}
        self.model_runner = get_local_model_runner(str(settings.local_model_path))
        self.user_info = {
            "name": user_name,
            "city_id": user_city_id,
            "travel_date_range": travel_date_range,
            "start_coordinates": start_coordinates,
            "current_date": self._get_current_date(),
        }
        self._parse_travel_dates()
        self.tools = self._build_tools()

    def _build_tools(self) -> List[Dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": "search_travel_guide",
                    "description": "搜索旅行攻略信息，获取目的地的详细旅游信息",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "location": {"type": "string", "description": "目的地城市名称，如'北京'、'上海'"},
                            "search_mode": {"type": "string", "enum": ["vector", "keyword", "hybrid"], "default": "hybrid"},
                        },
                        "required": ["location"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_weather_info",
                    "description": "查询指定地点和时间段的天气信息",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "location": {"type": "string"},
                            "start_date": {"type": "string"},
                            "num_days": {"type": "integer"},
                        },
                        "required": ["location", "start_date"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "query_route",
                    "description": "查询两地之间的路线，包括步行、公交、驾车路线",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "start_location": {"type": "string"},
                            "end_location": {"type": "string"},
                            "city_code": {"type": "string", "default": "110000"},
                        },
                        "required": ["start_location", "end_location"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "recommend_hotels",
                    "description": "根据用户需求推荐酒店",
                    "parameters": {
                        "type": "object",
                        "properties": {"requirements": {"type": "string"}},
                        "required": ["requirements"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_hotel_reviews",
                    "description": "获取指定酒店的用户评价信息",
                    "parameters": {
                        "type": "object",
                        "properties": {"hotel_name": {"type": "string"}},
                        "required": ["hotel_name"],
                    },
                },
            },
        ]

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
            print(f"解析出发日期出错: {exc}")
            self.user_info["travel_start_date"] = "2025-09-15"
            self.user_info["travel_end_date"] = "2025-10-05"

    def add_to_history(self, role: str, content: str) -> None:
        self.conversation_history.append({"role": role, "content": content})
        if len(self.conversation_history) > 20:
            self.conversation_history = self.conversation_history[-20:]

    def search_travel_guide(self, location: str, search_mode: str = "hybrid") -> str:
        try:
            response = requests.post(
                f"{self.rag_api_url}/search",
                json={"query": location, "search_type": search_mode, "limit": 3},
                timeout=10,
            )
            if response.status_code != 200:
                return "旅行攻略查询服务暂时不可用"
            result = response.json()
            guides = [item["content"] for item in result.get("results", []) if "content" in item]
            return "\n\n".join(guides) if guides else "未找到相关旅行攻略信息"
        except Exception as exc:
            return f"旅行攻略查询出错: {exc}"

    def get_weather_info(self, location: str, start_date: str, num_days: int = 1) -> str:
        try:
            city_id_map = {"北京": "101010100", "上海": "101020100", "广州": "101280101", "深圳": "101280601", "杭州": "101210101", "南京": "101190101"}
            if location in city_id_map:
                location_id = city_id_map[location]
            elif location.isdigit():
                location_id = location
            else:
                location_id = self.user_info["city_id"]

            weather_list = get_weather_by_date_range(location_id, start_date, num_days)
            if not weather_list:
                return f"无法获取{location}在{start_date}起{num_days}天的天气信息"

            lines = [f"天气信息({location} - {start_date}起{num_days}天):"]
            for index, weather in enumerate(weather_list, 1):
                lines.append(f"\n第{index}天 ({weather['日期']}):")
                lines.append(f"  白天: {weather['白天天气']}，夜间: {weather['夜间天气']}")
                lines.append(f"  温度: {weather['最低温']} ~ {weather['最高温']}")
            return "\n".join(lines)
        except Exception as exc:
            return f"天气查询出错: {exc}"

    def query_route(self, start_location: str, end_location: str, city_code: str = "110000") -> str:
        try:
            if "," in start_location and len(start_location.split(",")) == 2:
                start_coords = start_location
            elif start_location == "当前位置":
                start_coords = self.user_info["start_coordinates"]
            else:
                try:
                    start_coords = geocode(start_location)
                except Exception:
                    start_coords = self.user_info["start_coordinates"]

            routes = query_routes(start_coords, end_location, city_code)
            lines = [f"从 {start_location} 到 {end_location} 的路线:"]
            for mode, info in routes.items():
                lines.append(f"\n【{mode}】")
                if not info:
                    lines.append("暂无路线信息")
                    continue
                lines.append(f"总时间: {info['总时间(分钟)']}分钟")
                if "总距离(米)" in info:
                    lines.append(f"总距离: {info['总距离(米)']}米")
                if info.get("票价(元)") not in [None, "未知"]:
                    lines.append(f"票价: {info['票价(元)']}元")
                if info.get("过路费(元)") not in [None, "0"]:
                    lines.append(f"过路费: {info['过路费(元)']}元")
                if info.get("详细路线"):
                    lines.append("路线: " + " → ".join(info["详细路线"][:3]))
            return "\n".join(lines)
        except Exception as exc:
            return f"路线查询出错: {exc}"

    def recommend_hotels(self, requirements: str) -> str:
        try:
            hotels = get_hotel_recommendations(requirements)
            if not hotels:
                return "暂时没有找到符合您需求的酒店推荐"
            lines = ["根据您的需求，推荐以下酒店:"]
            for index, hotel in enumerate(hotels[:3], 1):
                lines.append(f"\n酒店{index}: {hotel['hotel_name']}")
                lines.append(f"位置: {hotel['location']}")
                if hotel.get("price_range"):
                    lines.append(f"价格: {hotel['price_range']}")
                if hotel.get("rating"):
                    lines.append(f"评分: {hotel['rating']}/5")
                if hotel.get("amenities"):
                    lines.append(f"设施: {', '.join(hotel['amenities'][:4])}")
                if hotel.get("distance_to_transport"):
                    lines.append(f"交通: {hotel['distance_to_transport']}")
            return "\n".join(lines)
        except Exception as exc:
            return f"酒店推荐出错: {exc}"

    def get_hotel_reviews_func(self, hotel_name: str) -> str:
        try:
            reviews = get_hotel_reviews(hotel_name)
            if not reviews:
                return f"暂时没有找到{hotel_name}的用户评价信息"
            lines = [f"{hotel_name}的用户评价:"]
            for index, review in enumerate(reviews[:2], 1):
                lines.append(f"\n评价{index}:")
                lines.append(f"评分: {review.get('rating', '未知')}/5")
                lines.append(f"评论: {review.get('review_content', '')}")
            return "\n".join(lines)
        except Exception as exc:
            return f"酒店评价查询出错: {exc}"

    def _should_continue_tool_chain(self, function_name: str, result: str) -> bool:
        if function_name == "recommend_hotels":
            return "酒店" in result and ("位置" in result or "价格" in result)
        if function_name == "search_travel_guide":
            return not ("未找到" in result or "不可用" in result or len(result.strip()) < 50)
        return False

    def call_function(self, function_name: str, arguments: dict) -> str:
        if function_name == "search_travel_guide":
            return self.search_travel_guide(arguments.get("location", ""), arguments.get("search_mode", "hybrid"))
        if function_name == "get_weather_info":
            return self.get_weather_info(arguments.get("location", ""), arguments.get("start_date", self.user_info["travel_start_date"]), arguments.get("num_days", 1))
        if function_name == "query_route":
            return self.query_route(arguments.get("start_location", self.user_info["start_coordinates"]), arguments.get("end_location", ""), arguments.get("city_code", "110000"))
        if function_name == "recommend_hotels":
            return self.recommend_hotels(arguments.get("requirements", ""))
        if function_name == "get_hotel_reviews":
            return self.get_hotel_reviews_func(arguments.get("hotel_name", ""))
        return f"未知函数: {function_name}"

    def _build_system_prompt(self) -> str:
        return f"""
你是一个专业的旅行助手。请严格围绕旅行场景回答，并优先按下面的工具链工作：

1. 旅行规划：先调用 `search_travel_guide`，再按需要调用 `get_weather_info`。
2. 路线导航：优先调用 `query_route`。
3. 酒店相关：先调用 `recommend_hotels`，再调用 `get_hotel_reviews`。
4. 信息不足时先追问，不要猜测。
5. 非旅行相关问题礼貌拒绝。

用户信息：
- 用户名: {self.user_info['name']}
- 当前城市ID: {self.user_info['city_id']}
- 出发日期: {self.user_info['travel_date_range']}
- 起点坐标: {self.user_info['start_coordinates']}
""".strip()

    def process_user_input(self, user_input: str) -> str:
        t_start = time.time()
        self.last_metrics = {}
        self.add_to_history("user", user_input)
        messages: List[Dict[str, Any]] = [{"role": "system", "content": self._build_system_prompt()}]
        messages.extend(self.conversation_history)

        try:
            seen_tools = set()
            first_round_latency_ms = 0.0
            followup_latency_ms = 0.0
            final_round_latency_ms = 0.0
            tool_calls_metrics: List[Dict[str, Any]] = []

            for round_index in range(4):
                assistant_text, latency_ms = self.model_runner.generate(messages, tools=self.tools)
                assistant_content = strip_tool_call_blocks(assistant_text).strip()
                parsed_tool_calls = extract_tool_calls(assistant_text)

                if round_index == 0:
                    first_round_latency_ms = latency_ms
                elif parsed_tool_calls:
                    followup_latency_ms += latency_ms
                else:
                    final_round_latency_ms = latency_ms

                if not parsed_tool_calls:
                    content = assistant_content or assistant_text.strip()
                    if not content:
                        content = "抱歉，我暂时无法生成有效回复。"
                    self.add_to_history("assistant", content)
                    t_end = time.time()
                    self.last_metrics = {
                        "total_latency_ms": (t_end - t_start) * 1000.0,
                        "first_api_latency_ms": first_round_latency_ms,
                        "second_api_latency_ms": followup_latency_ms,
                        "final_api_latency_ms": final_round_latency_ms,
                        "tool_calls": tool_calls_metrics,
                    }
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
                    tool_key = (
                        function_name,
                        json.dumps(arguments, ensure_ascii=False, sort_keys=True),
                    )
                    if tool_key in seen_tools:
                        continue

                    seen_tools.add(tool_key)
                    had_new_tool = True
                    tool_call_id = f"call_{round_index}_{tool_index}"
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

                    result = self.call_function(function_name, arguments)
                    pending_tool_results.append((tool_call_id, result))
                    tool_calls_metrics.append(
                        {
                            "name": function_name,
                            "should_continue_chain": self._should_continue_tool_chain(function_name, result),
                        }
                    )

                if not had_new_tool:
                    fallback_content = assistant_content or strip_tool_call_blocks(assistant_text) or "抱歉，我在本地推理时陷入了重复工具调用。"
                    self.add_to_history("assistant", fallback_content.strip())
                    t_end = time.time()
                    self.last_metrics = {
                        "total_latency_ms": (t_end - t_start) * 1000.0,
                        "first_api_latency_ms": first_round_latency_ms,
                        "second_api_latency_ms": followup_latency_ms,
                        "final_api_latency_ms": final_round_latency_ms,
                        "tool_calls": tool_calls_metrics,
                        "error": "重复工具调用被提前终止",
                    }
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

            final_text, final_round_latency_ms = self.model_runner.generate(messages, tools=self.tools)
            final_content = strip_tool_call_blocks(final_text).strip() or final_text.strip() or "抱歉，我未能在限定轮次内完成推理。"
            self.add_to_history("assistant", final_content)
            t_end = time.time()
            self.last_metrics = {
                "total_latency_ms": (t_end - t_start) * 1000.0,
                "first_api_latency_ms": first_round_latency_ms,
                "second_api_latency_ms": followup_latency_ms,
                "final_api_latency_ms": final_round_latency_ms,
                "tool_calls": tool_calls_metrics,
                "warning": "达到最大工具轮次后返回最终生成结果",
            }
            return final_content
        except Exception as exc:
            error_msg = f"处理请求时出错: {exc}"
            self.add_to_history("assistant", error_msg)
            t_end = time.time()
            self.last_metrics = {
                "total_latency_ms": (t_end - t_start) * 1000.0,
                "first_api_latency_ms": 0.0,
                "second_api_latency_ms": 0.0,
                "final_api_latency_ms": 0.0,
                "tool_calls": [],
                "error": str(exc),
            }
            return error_msg
