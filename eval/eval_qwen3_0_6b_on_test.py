#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
在合并后的测试集 `merged_test_final_v1.json` 上**直接调用本地 qwen3-0.6B 模型**，
对每一个 query 做意图路由和工具规划，并用 gold 的 `eval_meta` 做评估。

对于每条样本，脚本会：
1. 从 JSON 中读取：
   - `conversation`：只使用第一个 user 的 query 作为输入问题；
   - `eval_meta`：作为 gold 标签（意图 + gold 工具序列等）。
2. 构造一个专门的评估 prompt，让 qwen3-0.6B 输出一个 JSON，对该 query 进行：
   - 意图分类（intent_label，对齐到以下枚举之一）：
     - "旅行规划" / "问路/地图导航" / "酒店相关" / "闲聊" / "拒绝回答"
   - 选择使用的工作流（workflow_id，可选，用于分析）
   - 工具调用序列及其参数（tools: [{name, arguments}, ...]）
3. 从模型 JSON 输出中解析出：
   - 预测意图：intent_pred
   - 预测工具调用序列：tool_calls_pred（只看 name 序列）
   - 推理延迟：latency_ms（真实的生成耗时）
4. 与 gold 比较，计算：
   - 意图识别准确率（intent accuracy）
   - 工具调用准确率（tool-call accuracy，严格比较整个 name 序列）
   - 推理延迟统计：平均值 / P50 / P95 / P99
   - 端到端任务成功率：**同时预测对意图 & 工具序列** 视为成功

使用方式示例：
    python eval/eval_qwen3_0_6b_on_test.py \\
        --gold_file merged_test_final_v1.json \\
        --model_name_or_path /root/autodl-tmp/Agent+SFT/qwen3-0_6b_lora_v2_last_assistant \\
        --max_samples 0
"""

import argparse
import json
import math
import os
import sys
import time
import warnings
import random
from typing import Any, Dict, List, Tuple, Optional

# 若未显式要求使用 GPU，则隐藏 CUDA 设备，避免 peft/bitsandbytes 因本机 CUDA 库不兼容而报错
# 需要 GPU 评估时请设置环境变量: EVAL_USE_GPU=1
if os.environ.get("EVAL_USE_GPU", "").strip() not in ("1", "true", "yes"):
    os.environ["CUDA_VISIBLE_DEVICES"] = ""

# 静默掉常见的无关 warning（bitsandbytes CPU 提示、生成 flags 提示等）
warnings.filterwarnings(
    "ignore",
    message="The installed version of bitsandbytes was compiled without GPU support.*",
)

from tqdm import tqdm
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


def load_json_list(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError(f"{path} 必须是 JSON 数组。")
    return data


ERROR_SUBSTRINGS = [
    "Error code: 400",
    "Access denied",
    "Arrearage",
    "SchemaNotReadyException",
    "Milvus",
    "travel_guides' not exist",
]


def is_bad_sample(sample: Dict[str, Any]) -> bool:
    """
    判定样本是否为“明显坏样本”，例如上游 API/RAG 报错被写进对话。
    这些样本不参与评估，以保证测试集质量。
    """
    conv = sample.get("conversation") or []
    for msg in conv:
        content = str(msg.get("content", ""))
        for kw in ERROR_SUBSTRINGS:
            if kw in content:
                return True
    return False


def extract_gold_labels(sample: Dict[str, Any]) -> Tuple[str, List[str]]:
    """
    从 gold 样本中抽取：
    - gold_intent: eval_meta.intent_label
    - gold_tools:  eval_meta.tool_calls（若不存在则为空列表）
    """
    meta = sample.get("eval_meta", {}) or {}
    intent = meta.get("intent_label", "")
    tools = meta.get("tool_calls") or []
    # 统一成字符串列表
    if not isinstance(tools, list):
        tools = []
    tools = [str(t) for t in tools]
    return str(intent), tools


def compute_percentile(values: List[float], pct: float) -> float:
    """简单的百分位数计算，values 需为已排序列表，pct ∈ (0, 100]"""
    if not values:
        return float("nan")
    if pct <= 0:
        return values[0]
    if pct >= 100:
        return values[-1]
    k = (pct / 100.0) * (len(values) - 1)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return values[int(k)]
    d0 = values[f] * (c - k)
    d1 = values[c] * (k - f)
    return d0 + d1


def build_eval_suffix_instruction() -> str:
    """
    评估专用补充说明：在原始系统提示后追加一小段，
    仅要求模型在“第一条 assistant 回复的最开头”用一行 JSON 明确写出意图标签，
    然后空一行再正常按原有旅行助手规则对话与工具调用。
    """
    return (
        "\n\n【评估任务说明】\n"
        "仅用于离线评估，请在你**第一条 assistant 回复的最开头**，单独一行输出一个 JSON：\n"
        "{\"intent_label\": \"旅行规划\"}\n"
        "其中 intent_label 必须是下面枚举之一：\"旅行规划\"、\"问路/地图导航\"、\"酒店相关\"、\"闲聊\"、\"拒绝回答\"。\n"
        "这一行 JSON 之后请先换行，然后再继续按照旅行助手的正常规则与用户对话、判断是否需要调用工具、以及进行工具调用。\n"
        "后续的 assistant 回复中不要再重复输出这个意图 JSON。"
    )


def extract_gold_tools_with_args(sample: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    从原始 conversation 中提取包含参数的 gold 工具调用信息，
    形如 [{"name": ..., "arguments": {...}}, ...]
    """
    conv = sample.get("conversation") or []
    tools_full: List[Dict[str, Any]] = []
    for msg in conv:
        if msg.get("role") != "assistant":
            continue
        tc_list = msg.get("tool_calls") or []
        if not isinstance(tc_list, list):
            continue
        for tc in tc_list:
            func = tc.get("function") or {}
            name = func.get("name")
            args_raw = func.get("arguments")
            if not name:
                continue
            try:
                if isinstance(args_raw, str):
                    args = json.loads(args_raw)
                elif isinstance(args_raw, dict):
                    args = args_raw
                else:
                    args = {}
            except Exception:
                args = {}
            tools_full.append({"name": str(name), "arguments": args})
    return tools_full


def evaluate(
    gold_path: str,
    model_name_or_path: str,
    max_samples: int = 0,
    max_new_tokens: int = 256,
    device: Optional[str] = None,
    max_rounds: int = 5,
    save_conversations_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """
    加载 qwen3-0.6B 模型，对测试集每条 query 按“真实 agent”方式跑完整一轮对话：
    - 从 system + user 开始
    - 让模型生成 <tool_call> ... </tool_call>
    - 解析工具调用（仅记录 name + arguments），并追加 mock 的 tool 回复
    - 继续生成，直到不再出现新的 <tool_call>，视为最终 assistant 回复

    然后：
    - 基于“实际触发的工具序列”计算工具调用相关指标（严格序列匹配 + 宽松关键工具是否到位）
    - 可选：将每条样本完整对话写入单独 JSON 文件，便于人工分析
    """
    raw_data = load_json_list(gold_path)

    # 先按需截断，再过滤掉明显坏样本
    if max_samples and max_samples > 0:
        raw_data = raw_data[:max_samples]

    gold_data: List[Dict[str, Any]] = []
    filtered_bad = 0
    for s in raw_data:
        if is_bad_sample(s):
            filtered_bad += 1
            continue
        gold_data.append(s)

    n = len(gold_data)
    if n == 0:
        raise ValueError("数据为空。")

    # 如果需要保存对话，先创建目录（仅保存工具调用错误样本）
    if save_conversations_dir:
        os.makedirs(save_conversations_dir, exist_ok=True)

    # 加载模型与 tokenizer
    print(f"加载 tokenizer: {model_name_or_path}")
    tokenizer = AutoTokenizer.from_pretrained(
        model_name_or_path, trust_remote_code=True
    )
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    print(f"加载模型: {model_name_or_path}")
    model = AutoModelForCausalLM.from_pretrained(
        model_name_or_path,
        trust_remote_code=True,
    )

    # 默认在 CPU 上评估，避免 bitsandbytes/CUDA 相关问题
    if device is None:
        device = "cpu"
    print(f"使用设备: {device}")
    model = model.to(device)
    model.eval()

    def run_single_query_as_agent(
        system_prompt: str,
        user_query: str,
    ) -> Tuple[List[str], List[Dict[str, Any]], float, List[Dict[str, Any]]]:
        """
        从 system+user 开始，让模型按工具调用工作流“真实地”跑完一次：
        - messages: 对话历史（system + user + 多轮 assistant/tool）
        - 返回：
          - pred_tool_names: 实际出现的工具 name 序列
          - pred_tools_full: [{name, arguments}, ...]
          - total_latency_ms: 多轮生成总耗时
          - messages: 完整多轮对话

        对话逻辑参考 TravelAssistantFuncCall，增加：
        - 工具调用去重：同名且参数完全相同的工具只记录第一次
        - 防止死循环：某一轮若只出现重复工具调用，则认为模型陷入重复，提前结束
        """
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_query},
        ]
        pred_tool_names: List[str] = []
        pred_tools_full: List[Dict[str, Any]] = []
        total_latency_ms: float = 0.0
        # 记录已经调用过的 (name, arguments) 组合，避免重复调用
        seen_tools: set = set()

        for _round in range(max_rounds):
            # 构造当前轮输入
            try:
                inputs = tokenizer.apply_chat_template(
                    messages,
                    add_generation_prompt=True,
                    return_tensors="pt",
                )
            except TypeError:
                # 退化为简单拼接
                text = f"系统: {system_prompt}\n\n用户: {user_query}\n\n请继续作为旅行助手对话。"
                inputs = tokenizer(text, return_tensors="pt")

            # 统一移动到目标设备
            if isinstance(inputs, torch.Tensor):
                model_inputs = {"input_ids": inputs.to(device)}
                input_len = model_inputs["input_ids"].shape[-1]
            elif isinstance(inputs, dict):
                model_inputs = {k: v.to(device) for k, v in inputs.items()}
                input_len = model_inputs["input_ids"].shape[-1]
            else:
                raise TypeError(f"无法处理的 tokenizer 输出类型: {type(inputs)}")

            # 一轮生成
            with torch.no_grad():
                start_ts = time.time()
                output_ids = model.generate(
                    **model_inputs,
                    max_new_tokens=max_new_tokens,
                    do_sample=False,
                )
                end_ts = time.time()
            total_latency_ms += (end_ts - start_ts) * 1000.0

            gen_ids = output_ids[0][input_len:]
            assistant_text = tokenizer.decode(
                gen_ids, skip_special_tokens=True
            ).strip()

            messages.append({"role": "assistant", "content": assistant_text})

            # 如果这一轮没有任何 tool_call，则认为对话结束
            if "<tool_call>" not in assistant_text:
                break

            # 解析当前轮所有的 <tool_call>...</tool_call>
            search_pos = 0
            had_new_tool_this_round = False
            while True:
                start_tag = assistant_text.find("<tool_call>", search_pos)
                if start_tag == -1:
                    break
                end_tag = assistant_text.find("</tool_call>", start_tag)
                if end_tag == -1:
                    break
                inner = assistant_text[
                    start_tag + len("<tool_call>") : end_tag
                ].strip()
                search_pos = end_tag + len("</tool_call>")

                try:
                    tc = json.loads(inner)
                except Exception:
                    continue

                name = str(tc.get("name", ""))
                arguments = tc.get("arguments", {})
                # 以 (name, arguments_json) 作为唯一键，避免重复
                args_key = json.dumps(arguments, sort_keys=True, ensure_ascii=False)
                tool_key = (name, args_key)

                if tool_key in seen_tools:
                    # 完全重复的工具调用，视作模型陷入重复，不再追加 mock 结果
                    continue

                seen_tools.add(tool_key)
                had_new_tool_this_round = True

                pred_tool_names.append(name)
                pred_tools_full.append({"name": name, "arguments": arguments})

                # 追加 mock 的 tool 回复，保证模型能继续往下推理
                mock_content = (
                    f"[MOCK TOOL RESULT] name={name}, "
                    f"arguments={json.dumps(arguments, ensure_ascii=False)}"
                )
                messages.append({"role": "tool", "content": mock_content})

            # 如果这一轮解析到的 tool_call 全部都是重复的（即没有新增工具），
            # 说明模型在重复同样的调用，提前结束，避免无限循环。
            if not had_new_tool_this_round:
                break

        return pred_tool_names, pred_tools_full, total_latency_ms, messages

    tool_seq_correct = 0          # 严格的完整工具序列匹配
    relaxed_tool_success = 0      # 按 workflow 检查关键工具是否到位

    latencies: List[float] = []
    tool_mismatch_examples: List[Dict[str, Any]] = []
    # 仅记录工具调用序列错误样本的完整 QA，对话按 batch(10 条) 写入 JSON
    error_conversations: List[Dict[str, Any]] = []

    for idx, sample in enumerate(tqdm(gold_data, desc="评估进度", unit="sample")):
        conversation = sample.get("conversation") or []
        if not conversation:
            continue

        # 取原始 system 提示（包含完整工作流说明）
        first_msg = conversation[0]
        if first_msg.get("role") == "system":
            base_system_prompt = str(first_msg.get("content", ""))
        else:
            base_system_prompt = ""

        # 取第一个 user 的 query 作为评估输入
        user_query = None
        for msg in conversation:
            if msg.get("role") == "user":
                user_query = msg.get("content", "")
                break
        if not user_query:
            continue

        gold_intent, gold_tools = extract_gold_labels(sample)
        gold_tools_full = extract_gold_tools_with_args(sample)

        # 评估阶段不再要求模型显式输出 intent JSON，
        # 仅按原有 system 提示规则真实执行工具调用工作流。
        system_prompt = base_system_prompt

        try:
            (
                pred_tools,
                pred_tools_full,
                latency_ms,
                dialog_messages,
            ) = run_single_query_as_agent(
                system_prompt=system_prompt,
                user_query=user_query,
            )
        except Exception as e:
            # 若某条样本在 agent 运行中异常，记录为空预测并继续
            pred_tools = []
            pred_tools_full = []
            latency_ms = 0.0
            dialog_messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_query},
                {"role": "assistant", "content": f"[EVAL ERROR] {repr(e)}"},
            ]

        latencies.append(latency_ms)

        # 工具调用准确率（严格：完整序列完全相等）
        if gold_tools == pred_tools:
            tool_seq_correct += 1
        else:
            # 记录工具调用不一致的样本（摘要），后面随机打印 10 个例子
            tool_mismatch_examples.append(
                {
                    "query": user_query,
                    "gold_intent": gold_intent,
                    "gold_tool_names": gold_tools,
                    "gold_tools_full": gold_tools_full,
                    "pred_tool_names": pred_tools,
                    "pred_tools_full": pred_tools_full,
                }
            )
            # 若需要保存完整对话，只对“错误样本”进行记录
            if save_conversations_dir:
                convo_record = {
                    "index": idx,
                    "user_query": user_query,
                    "gold_intent": gold_intent,
                    "gold_tool_names": gold_tools,
                    "gold_tools_full": gold_tools_full,
                    "pred_tool_names": pred_tools,
                    "pred_tools_full": pred_tools_full,
                    "latency_ms": latency_ms,
                    "messages": dialog_messages,
                }
                error_conversations.append(convo_record)

        # 宽松工具成功：根据 workflow/intent，仅检查关键工具是否到位
        relaxed_ok = False
        if gold_intent:
            # 将中文意图映射到 workflow 语义
            intent = gold_intent
            gset = set(gold_tools)
            pset = set(pred_tools)

            if intent == "旅行规划":
                # 旅行规划：至少应调用 search_travel_guide；
                # 若 gold 里需要 get_weather_info，则预测中也应包含
                needed = {"search_travel_guide"}
                if "get_weather_info" in gset:
                    needed.add("get_weather_info")
                relaxed_ok = needed.issubset(pset)
            elif intent == "问路/地图导航":
                # 问路：至少应调用 query_route
                relaxed_ok = ("query_route" in pset) if "query_route" in gset else True
            elif intent == "酒店相关":
                # 酒店：有推荐则要求 recommend_hotels，有评价则要求 get_hotel_reviews
                needed = set()
                if "recommend_hotels" in gset:
                    needed.add("recommend_hotels")
                if "get_hotel_reviews" in gset:
                    needed.add("get_hotel_reviews")
                relaxed_ok = needed.issubset(pset) if needed else True
            elif intent in ("闲聊", "拒绝回答"):
                # 闲聊/拒答：不应调用工具
                relaxed_ok = len(pred_tools) == 0

        if relaxed_ok:
            relaxed_tool_success += 1

    # 将所有工具调用错误样本按 batch (每 10 条) 写入 JSON 文件
    if save_conversations_dir and error_conversations:
        batch_size = 10
        num_batches = (len(error_conversations) + batch_size - 1) // batch_size
        for b in range(num_batches):
            start = b * batch_size
            end = min((b + 1) * batch_size, len(error_conversations))
            batch_records = error_conversations[start:end]
            out_path = os.path.join(
                save_conversations_dir, f"tool_call_errors_batch_{b:04d}.json"
            )
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(batch_records, f, ensure_ascii=False, indent=2)

    metrics: Dict[str, Any] = {}

    metrics["num_samples"] = n
    metrics["filtered_bad_samples"] = filtered_bad
    metrics["tool_call_seq_accuracy"] = tool_seq_correct / n if n > 0 else 0.0

    # 延迟统计
    if latencies:
        latencies_sorted = sorted(latencies)
        metrics["latency_ms"] = {
            "count": len(latencies_sorted),
            "mean": sum(latencies_sorted) / len(latencies_sorted),
            "p50": compute_percentile(latencies_sorted, 50),
            "p95": compute_percentile(latencies_sorted, 95),
            "p99": compute_percentile(latencies_sorted, 99),
        }
    else:
        metrics["latency_ms"] = {
            "count": 0,
            "mean": float("nan"),
            "p50": float("nan"),
            "p95": float("nan"),
            "p99": float("nan"),
        }

    # 宽松工具调用成功率
    metrics["tool_call_relaxed_accuracy"] = relaxed_tool_success / n if n > 0 else 0.0

    # 随机抽取若干个工具调用错误的样本，只保留少量示例
    if tool_mismatch_examples:
        k = min(10, len(tool_mismatch_examples))
        metrics["sample_tool_mismatches"] = random.sample(tool_mismatch_examples, k)

    return metrics


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="在 merged_test_final_v1.json 上直接评估本地 qwen3-0.6B 模型的各项指标。"
    )
    parser.add_argument(
        "--gold_file",
        type=str,
        required=True,
        help="带有 eval_meta 的 gold 文件路径，如 merged_test_final_v1.json",
    )
    parser.add_argument(
        "--model_name_or_path",
        type=str,
        required=True,
        help="本地 qwen3-0.6B 模型路径，例如 /root/autodl-tmp/Agent+SFT/qwen3-0_6b_lora_v2_last_assistant",
    )
    parser.add_argument(
        "--max_samples",
        type=int,
        default=0,
        help="仅评估前 N 条样本，0 表示评估全部样本。",
    )
    parser.add_argument(
        "--max_new_tokens",
        type=int,
        default=256,
        help="单条样本生成的最大 token 数。",
    )
    parser.add_argument(
        "--device",
        type=str,
        default=None,
        help="设备，如 cuda / cpu，默认自动检测。",
    )
    parser.add_argument(
        "--output_file",
        type=str,
        default="/root/autodl-tmp/Agent+SFT/eval/eval_qwen3_0_6b_on_test.json",
        help="可选，将评估结果写入该 JSON 文件。",
    )
    parser.add_argument(
        "--max_rounds",
        type=int,
        default=5,
        help="单条样本中最多允许的对话轮数（assistant/tool 循环轮数）。",
    )
    parser.add_argument(
        "--save_conversations_dir",
        type=str,
        default="",
        help="若非空，则将每条样本的完整对话保存为该目录下的单独 JSON 文件。",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    metrics = evaluate(
        gold_path=args.gold_file,
        model_name_or_path=args.model_name_or_path,
        max_samples=args.max_samples,
        max_new_tokens=args.max_new_tokens,
        device=args.device,
        max_rounds=args.max_rounds,
        save_conversations_dir=args.save_conversations_dir or None,
    )

    print("==== 评估结果 ====")
    print(f"样本数: {metrics['num_samples']}")
    print(f"工具调用序列准确率: {metrics['tool_call_seq_accuracy'] * 100:.2f}%")

    lat = metrics["latency_ms"]
    print(
        "推理延迟 (ms): "
        f"count={lat['count']}, mean={lat['mean']:.2f}, "
        f"p50={lat['p50']:.2f}, p95={lat['p95']:.2f}, p99={lat['p99']:.2f}"
    )

    # 在终端随机打印最多 10 个工具调用错误示例，便于人工检查
    examples = metrics.get("sample_tool_mismatches") or []
    if examples:
        print("\n==== 随机工具调用错误样本（最多10条） ====")
        for i, ex in enumerate(examples, 1):
            print(f"\n[{i}] 原始Query: {ex['query']}")
            print(f"    Gold意图: {ex['gold_intent']}")
            print(f"    Gold工具(含参数):")
            for t in ex.get("gold_tools_full", []):
                print(f"      - name={t['name']}, arguments={t.get('arguments', {})}")
            print(f"    预测工具(含参数):")
            for t in ex.get("pred_tools_full", []):
                print(f"      - name={t['name']}, arguments={t.get('arguments', {})}")

    if args.output_file:
        with open(args.output_file, "w", encoding="utf-8") as f:
            json.dump(metrics, f, ensure_ascii=False, indent=2)
        print(f"\n详细指标已写入: {args.output_file}")


if __name__ == "__main__":
    main()

