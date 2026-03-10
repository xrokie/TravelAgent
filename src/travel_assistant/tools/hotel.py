from __future__ import annotations

import json
from typing import Any, Dict, List

from ..llm import call_llm


def get_hotel_recommendations(user_requirements: str, model_name: str = "qwen-plus") -> List[Dict[str, Any]]:
    system_prompt = """你是一个专业的酒店推荐专家。根据用户需求，推荐合适的酒店。
请严格按照以下JSON格式返回酒店推荐列表：

[
  {
    "hotel_name": "酒店名称",
    "location": "具体位置/地址"
  }
]

请返回1个推荐酒店，确保数据真实合理。只返回JSON数组格式，不要其他文字。请用中文填写内容。也可以返回为空，表示没有找到合适的酒店。但是整体JSON格式要正确，只是key对应的value为空"""
    user_prompt = f"""用户需求：{user_requirements}

请根据以上需求推荐合适的酒店，返回JSON格式的酒店列表。"""
    try:
        response = call_llm(model_name, user_prompt, system_prompt, stream=False, show_thinking=False)
        return _parse_list_response(response) or _generate_fallback_hotels()
    except Exception as exc:
        print(f"调用LLM时出错: {exc}")
        return _generate_fallback_hotels()


def get_hotel_reviews(hotel_name: str, model_name: str = "qwen-plus") -> List[Dict[str, Any]]:
    system_prompt = """你是一个酒店评论数据专家。根据酒店名称，生成真实合理，包含了正面负面的用户评论。
请严格按照以下JSON格式返回评论列表：

[
  {
    "reviewer_name": "评论者昵称",
    "rating": 4,
    "review_date": "2024-12-15",
    "review_content": "详细的评论内容，要真实自然"
  }
]

请返回1条评论，确保评论内容真实自然，直接输出评价的文字即可。请用中文填写内容。3-5句话，要真实，可以正面也可以负面"""
    user_prompt = f"""用户问题：{hotel_name}怎么样

请回答这个问题，不要输出其他文字"""
    try:
        response = call_llm(model_name, user_prompt, system_prompt, stream=False, show_thinking=False)
        return _parse_list_response(response) or _generate_fallback_reviews()
    except Exception as exc:
        print(f"调用LLM时出错: {exc}")
        return _generate_fallback_reviews()


def _parse_list_response(response: str):
    try:
        json_start = response.find("[")
        json_end = response.rfind("]") + 1
        payload = response[json_start:json_end] if json_start != -1 and json_end > json_start else response.strip()
        return json.loads(payload)
    except Exception:
        return None


def _generate_fallback_hotels() -> List[Dict[str, Any]]:
    return [{"hotel_name": "假日酒店", "location": "市中心商业区", "price_range": "400-600元/晚", "room_types": ["标准间", "豪华间", "套房"], "rating": 4.2, "amenities": ["免费WiFi", "健身房", "早餐", "停车场"], "distance_to_transport": "地铁站500米"}]


def _generate_fallback_reviews() -> List[Dict[str, Any]]:
    return [{"reviewer_name": "旅行达人小王", "rating": 4, "review_date": "2024-12-15", "review_content": "酒店位置很好，房间干净整洁，服务人员态度友好。早餐种类丰富，性价比不错。"}]
