#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
根据原始测试集 `travel_assistant_test_dataset.json` 和对话形式的
`merged_test_final.json`，生成带有 eval_meta 的
`merged_test_final_with_eval_meta.json`。

用途：
- 为没有 eval_meta 的老测试集补上 Gold 意图标签和期望工具调用序列，
  方便直接使用 `eval_qwen3_0_6b_on_test.py` 做高质量评估。

Gold 标注策略（规则化）：
1. 意图标签 `intent_label` 基于原始 `工作流` 字段：
   - 1 -> "旅行规划"
   - 2 -> "问路/地图导航"
   - 3 -> "酒店相关"
   - 4 -> "闲聊"
   - 5 -> "拒绝回答"

2. 工具调用序列 `tool_calls` 采用理想工作流规则（不依赖历史 Teacher 是否真的这么做）：
   - 工作流 1（旅行规划）：
       ["search_travel_guide", "get_weather_info"]
   - 工作流 2（问路/地图导航）：
       ["query_route"]
   - 工作流 3（酒店相关）：
       * 若用户问题中包含 "怎么样"、"评价"、"好不好" → 视为 3B 酒店评价：
           ["get_hotel_reviews"]
       * 否则视为 3A 酒店推荐：
           ["recommend_hotels", "get_hotel_reviews"]
   - 工作流 4（闲聊）：
       []
   - 工作流 5（拒绝回答 / 非旅行相关）：
       []

3. 其它 eval_meta 字段：
   - user_name      <- 原始 "用户名字"
   - city_id        <- 原始 "用户所处城市"
   - departure_date <- 原始 "出发日期"
   - workflow_id    <- 原始 "工作流"
   - has_followup   <- 原始 "是否追问" == "是"
   - latency_ms     <- 0.0  (占位，可在评估时重写)

运行示例：
    python eval/build_merged_test_with_eval_meta.py \\
        --raw_test_file travel_assistant_test_dataset.json \\
        --merged_conv_file merged_test_final.json \\
        --output_file merged_test_final_with_eval_meta.json
"""

import argparse
import json
from typing import Any, Dict, List


def load_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def map_workflow_to_intent(workflow_id: int) -> str:
    """将工作流ID映射为中文意图标签."""
    mapping = {
        1: "旅行规划",
        2: "问路/地图导航",
        3: "酒店相关",
        4: "闲聊",
        5: "拒绝回答",
    }
    return mapping.get(workflow_id, "未知意图")


def infer_tool_calls(workflow_id: int, user_query: str) -> List[str]:
    """根据工作流ID和用户问题，推断理想的工具调用序列."""
    q = user_query or ""

    if workflow_id == 1:
        # 旅行规划：理想情况先攻略，再天气
        return ["search_travel_guide", "get_weather_info"]
    if workflow_id == 2:
        # 问路/地图导航：只需要路线查询
        return ["query_route"]
    if workflow_id == 3:
        # 酒店相关：根据问句区分 3A 推荐 vs 3B 评价
        opinion_keywords = ["怎么样", "评价", "好不好", "口碑", "好用吗", "满意吗"]
        if any(kw in q for kw in opinion_keywords):
            # 酒店评价查询
            return ["get_hotel_reviews"]
        # 酒店推荐 + 评价
        return ["recommend_hotels", "get_hotel_reviews"]
    if workflow_id in (4, 5):
        # 闲聊 / 拒绝回答：不应调用任何工具
        return []
    # 兜底：未知工作流不调用工具
    return []


def build_eval_meta(raw_item: Dict[str, Any]) -> Dict[str, Any]:
    """从原始测试样本构建 eval_meta 字段."""
    workflow_id = int(raw_item.get("工作流", 0))
    intent_label = map_workflow_to_intent(workflow_id)
    user_query = str(raw_item.get("用户问题", ""))

    tool_calls = infer_tool_calls(workflow_id, user_query)

    eval_meta = {
        "user_name": raw_item.get("用户名字", ""),
        "city_id": raw_item.get("用户所处城市", ""),
        "departure_date": raw_item.get("出发日期", ""),
        "workflow_id": workflow_id,
        "intent_label": intent_label,
        "has_followup": raw_item.get("是否追问", "") == "是",
        "tool_calls": tool_calls,
        "latency_ms": 0.0,
    }
    return eval_meta


def build_with_eval_meta(
    raw_test_file: str,
    merged_conv_file: str,
    output_file: str,
) -> None:
    """
    根据用户 query 进行对齐：
    - 若在 merged_test_final.json 中能找到 raw_test_file 对应的 query，则为该条 merged 对话添加 eval_meta；
    - 若找不到匹配，则丢弃该条 raw 或 merged（不会写入输出）。
    这样可以处理样本数不一致但大部分条目一一对应的情况。
    """
    raw_list = load_json(raw_test_file)
    merged_list = load_json(merged_conv_file)

    if not isinstance(raw_list, list) or not isinstance(merged_list, list):
        raise ValueError("输入文件必须是 JSON 数组。")

    # 构建从 用户问题 -> 原始样本列表 的索引，防止同一 query 出现多次时混淆
    from collections import defaultdict

    raw_index: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for raw_item in raw_list:
        q = str(raw_item.get("用户问题", "")).strip()
        raw_index[q].append(raw_item)

    matched = 0
    unmatched_merged = 0
    unmatched_raw = 0  # 统计但不强制报错

    new_data: List[Dict[str, Any]] = []

    for merged_item in merged_list:
        conv = merged_item.get("conversation") or []
        # 找到第一个 user 的 content 作为 query
        user_query = None
        for msg in conv:
            if msg.get("role") == "user":
                user_query = str(msg.get("content", "")).strip()
                break

        if not user_query:
            unmatched_merged += 1
            continue

        raw_candidates = raw_index.get(user_query)
        if not raw_candidates:
            # 在原始测试集中找不到对应 query，这条 merged 样本丢弃
            unmatched_merged += 1
            continue

        # 弹出一个原始样本与之匹配
        raw_item = raw_candidates.pop(0)
        if not raw_candidates:
            # 若列表空了，删除该 key，方便后续统计 unmatched_raw
            raw_index.pop(user_query, None)

        eval_meta = build_eval_meta(raw_item)
        new_item = dict(merged_item)  # 浅拷贝
        new_item["eval_meta"] = eval_meta
        new_data.append(new_item)
        matched += 1

    # 统计仍有剩余但未被匹配到 merged 的原始样本数
    unmatched_raw = sum(len(v) for v in raw_index.values())

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(new_data, f, ensure_ascii=False, indent=2)

    print(
        f"已生成带 eval_meta 的测试集: {output_file}\n"
        f"- 原始样本数(raw): {len(raw_list)}\n"
        f"- 对话样本数(merged): {len(merged_list)}\n"
        f"- 成功匹配并写入的样本数: {matched}\n"
        f"- 未在 raw 中找到匹配 query 的 merged 样本数: {unmatched_merged}\n"
        f"- 未在 merged 中使用到的 raw 样本数: {unmatched_raw}"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="基于 travel_assistant_test_dataset.json 和 merged_test_final.json 生成带 eval_meta 的测试集。"
    )
    parser.add_argument(
        "--raw_test_file",
        type=str,
        default="travel_assistant_test_dataset.json",
        help="原始测试集 JSON 文件（包含 工作流 / 用户问题 等字段）。",
    )
    parser.add_argument(
        "--merged_conv_file",
        type=str,
        default="merged_test_final.json",
        help="合并后的对话形式测试集 JSON 文件（包含 conversation）。",
    )
    parser.add_argument(
        "--output_file",
        type=str,
        default="merged_test_final_with_eval_meta.json",
        help="输出文件路径。",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    build_with_eval_meta(
        raw_test_file=args.raw_test_file,
        merged_conv_file=args.merged_conv_file,
        output_file=args.output_file,
    )


if __name__ == "__main__":
    main()

