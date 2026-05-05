from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List

from .config import settings
from .tools.hotel import get_hotel_recommendations, get_hotel_reviews
from .tools.route import geocode, query_routes
from .tools.search import web_search_travel
from .tools.weather import get_weather_by_date_range


ToolHandler = Callable[[Dict[str, Any], Dict[str, Any]], str]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: Dict[str, Any]
    handler: ToolHandler
    required_config: str | None = None

    def openai_schema(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def _travel_guide(args: Dict[str, Any], context: Dict[str, Any]) -> str:
    local_http = context["local_http"]
    rag_api_url = context["rag_api_url"]
    location = str(args.get("location", "")).strip()
    search_mode = str(args.get("search_mode", "hybrid")).strip() or "hybrid"
    health_response = local_http.get(f"{rag_api_url}/health", timeout=5)
    if health_response.status_code >= 400:
        return f"旅行攻略查询服务暂时不可用（HTTP {health_response.status_code}）"
    location_response = local_http.post(
        f"{rag_api_url}/search_by_location",
        json={"city": location, "limit": 3},
        timeout=10,
    )
    if location_response.status_code == 200:
        guides = [
            item["content"]
            for item in location_response.json().get("results", [])
            if "content" in item
        ]
        if guides:
            return "\n\n".join(guides)
    response = local_http.post(
        f"{rag_api_url}/search",
        json={"query": location, "search_type": search_mode, "limit": 3},
        timeout=10,
    )
    if response.status_code != 200:
        return f"旅行攻略查询服务暂时不可用（HTTP {response.status_code}）"
    guides = [item["content"] for item in response.json().get("results", []) if "content" in item]
    return "\n\n".join(guides) if guides else "未找到相关旅行攻略信息"


def _weather(args: Dict[str, Any], context: Dict[str, Any]) -> str:
    user_info = context["user_info"]
    location = str(args.get("location", "")).strip()
    start_date = str(args.get("start_date") or user_info["travel_start_date"])
    num_days = int(args.get("num_days") or 1)
    city_id_map = {"北京": "101010100", "上海": "101020100", "广州": "101280101", "深圳": "101280601", "杭州": "101210101", "南京": "101190101"}
    if location in city_id_map:
        location_id = city_id_map[location]
    elif location.isdigit():
        location_id = location
    else:
        location_id = user_info["city_id"]
    weather_list = get_weather_by_date_range(location_id, start_date, num_days)
    if not weather_list:
        return f"无法获取{location}在{start_date}起{num_days}天的天气信息"
    lines = [f"天气信息({location} - {start_date}起{num_days}天):"]
    for index, weather in enumerate(weather_list, 1):
        lines.append(f"\n第{index}天 ({weather['日期']}):")
        lines.append(f"  白天: {weather['白天天气']}，夜间: {weather['夜间天气']}")
        lines.append(f"  温度: {weather['最低温']} ~ {weather['最高温']}")
    return "\n".join(lines)


def _route(args: Dict[str, Any], context: Dict[str, Any]) -> str:
    user_info = context["user_info"]
    start_location = str(args.get("start_location") or user_info["start_coordinates"])
    end_location = str(args.get("end_location", ""))
    city_code = str(args.get("city_code", "110000"))
    if not settings.amap_key:
        return "路线查询不可用: AMAP_KEY 未配置，无法调用高德地图服务"
    if not end_location:
        return "路线查询缺少目的地"
    if "," in start_location and len(start_location.split(",")) == 2:
        start_coords = start_location
    elif start_location == "当前位置":
        start_coords = user_info["start_coordinates"]
    else:
        try:
            start_coords = geocode(start_location)
        except Exception:
            start_coords = user_info["start_coordinates"]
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


def _hotels(args: Dict[str, Any], context: Dict[str, Any]) -> str:
    requirements = str(args.get("requirements", ""))
    hotels = get_hotel_recommendations(requirements)
    if not hotels:
        return "暂时没有找到符合您需求的酒店推荐。注意：当前酒店工具未接真实酒店库存，仅提供生成式建议。"
    lines = ["根据您的需求，推荐以下酒店（生成式建议，需二次核验真实价格和房态）:"]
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


def _hotel_reviews(args: Dict[str, Any], context: Dict[str, Any]) -> str:
    hotel_name = str(args.get("hotel_name", ""))
    reviews = get_hotel_reviews(hotel_name)
    if not reviews:
        return f"暂时没有找到{hotel_name}的用户评价信息。注意：当前评论工具未接真实评论源。"
    lines = [f"{hotel_name}的用户评价（生成式摘要，需二次核验）:"]
    for index, review in enumerate(reviews[:2], 1):
        lines.append(f"\n评价{index}:")
        lines.append(f"评分: {review.get('rating', '未知')}/5")
        lines.append(f"评论: {review.get('review_content', '')}")
    return "\n".join(lines)


def _web_search(args: Dict[str, Any], context: Dict[str, Any]) -> str:
    query = str(args.get("query", ""))
    limit = int(args.get("limit") or 5)
    result = web_search_travel(query, limit)
    if result.get("status") != "success":
        return f"联网搜索不可用: {result.get('error', '未知错误')}"
    lines = [f"联网搜索结果({result.get('provider')}):"]
    for index, item in enumerate(result.get("results", []), 1):
        lines.append(f"{index}. {item.get('title', '无标题')}")
        if item.get("snippet"):
            lines.append(f"   摘要: {item['snippet']}")
        if item.get("url"):
            lines.append(f"   来源: {item['url']}")
    return "\n".join(lines) if len(lines) > 1 else "联网搜索没有找到相关结果"


TOOL_REGISTRY: Dict[str, ToolSpec] = {
    "search_travel_guide": ToolSpec(
        name="search_travel_guide",
        description="搜索本地旅行攻略知识库，获取目的地的详细旅游信息",
        parameters={
            "type": "object",
            "properties": {
                "location": {"type": "string", "description": "目的地城市名称，如'北京'、'上海'"},
                "search_mode": {"type": "string", "enum": ["vector", "keyword", "hybrid"], "default": "hybrid"},
            },
            "required": ["location"],
        },
        handler=_travel_guide,
        required_config="rag_api_url",
    ),
    "get_weather_info": ToolSpec(
        name="get_weather_info",
        description="查询指定地点和时间段的天气信息；未配置天气 key 时返回本地 mock 天气",
        parameters={
            "type": "object",
            "properties": {
                "location": {"type": "string"},
                "start_date": {"type": "string"},
                "num_days": {"type": "integer"},
            },
            "required": ["location", "start_date"],
        },
        handler=_weather,
        required_config="qweather_api_key",
    ),
    "query_route": ToolSpec(
        name="query_route",
        description="查询两地之间的路线，包括步行、公交、驾车路线",
        parameters={
            "type": "object",
            "properties": {
                "start_location": {"type": "string"},
                "end_location": {"type": "string"},
                "city_code": {"type": "string", "default": "110000"},
            },
            "required": ["start_location", "end_location"],
        },
        handler=_route,
        required_config="amap_key",
    ),
    "recommend_hotels": ToolSpec(
        name="recommend_hotels",
        description="根据用户需求生成酒店建议；当前不是实时酒店库存查询",
        parameters={
            "type": "object",
            "properties": {"requirements": {"type": "string"}},
            "required": ["requirements"],
        },
        handler=_hotels,
    ),
    "get_hotel_reviews": ToolSpec(
        name="get_hotel_reviews",
        description="生成指定酒店的评价摘要；当前不是实时评论源查询",
        parameters={
            "type": "object",
            "properties": {"hotel_name": {"type": "string"}},
            "required": ["hotel_name"],
        },
        handler=_hotel_reviews,
    ),
    "web_search_travel": ToolSpec(
        name="web_search_travel",
        description="联网搜索旅游攻略、注意事项、近期开放信息和外部网页摘要",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索查询词"},
                "limit": {"type": "integer", "default": 5},
            },
            "required": ["query"],
        },
        handler=_web_search,
        required_config="search_api_key",
    ),
}


def get_tool_schemas() -> List[Dict[str, Any]]:
    return [tool.openai_schema() for tool in TOOL_REGISTRY.values()]


def get_tool_status() -> List[Dict[str, Any]]:
    statuses: List[Dict[str, Any]] = []
    for tool in TOOL_REGISTRY.values():
        configured = True
        note = "ready"
        if tool.required_config:
            value = getattr(settings, tool.required_config)
            configured = bool(value)
            note = "ready" if configured else f"missing {tool.required_config}"
        if tool.name == "get_weather_info" and not settings.qweather_api_key:
            note = "mock fallback"
            configured = True
        statuses.append(
            {
                "name": tool.name,
                "description": tool.description,
                "configured": configured,
                "status": note,
            }
        )
    return statuses


def execute_tool(
    name: str,
    arguments: Dict[str, Any],
    context: Dict[str, Any],
) -> Dict[str, Any]:
    started = time.time()
    if name not in TOOL_REGISTRY:
        return {
            "name": name,
            "status": "error",
            "content": f"未知函数: {name}",
            "latency_ms": 0.0,
            "error": "unknown_tool",
        }
    try:
        content = TOOL_REGISTRY[name].handler(arguments, context)
        return {
            "name": name,
            "status": "success",
            "content": content,
            "latency_ms": (time.time() - started) * 1000.0,
            "error": None,
        }
    except Exception as exc:
        return {
            "name": name,
            "status": "error",
            "content": f"{name} 调用失败: {exc}",
            "latency_ms": (time.time() - started) * 1000.0,
            "error": str(exc),
        }


def export_tools_json(path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(get_tool_schemas(), f, ensure_ascii=False, indent=2)
