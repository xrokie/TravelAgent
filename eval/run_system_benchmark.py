#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import statistics
import time
from pathlib import Path
from typing import Any, Dict, List

import requests


def load_cases(path: Path, max_samples: int) -> List[Dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("eval file must be a JSON array")
    if max_samples > 0:
        data = data[:max_samples]
    return data


def first_user_text(sample: Dict[str, Any]) -> str:
    for msg in sample.get("conversation") or sample.get("messages") or []:
        if msg.get("role") == "user":
            return str(msg.get("content", ""))
    return str(sample.get("query") or sample.get("用户问题") or "")


def expected_tools(sample: Dict[str, Any]) -> List[str]:
    meta = sample.get("eval_meta") or {}
    tools = meta.get("tool_calls") or []
    return [str(item) for item in tools if item]


def expected_intent(sample: Dict[str, Any]) -> str:
    return str((sample.get("eval_meta") or {}).get("intent_label") or "")


def percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((pct / 100) * (len(ordered) - 1))))
    return ordered[index]


def run(args: argparse.Namespace) -> Dict[str, Any]:
    cases = load_cases(Path(args.eval_file), args.max_samples)
    rows: List[Dict[str, Any]] = []
    for index, sample in enumerate(cases, 1):
        query = first_user_text(sample)
        if not query:
            continue
        session_id = f"eval-{int(time.time())}-{index}"
        started = time.time()
        try:
            resp = requests.post(
                f"{args.api_url.rstrip('/')}/chat",
                json={
                    "session_id": session_id,
                    "user_id": args.user_id,
                    "user_input": query,
                    "user_name": "评测用户",
                    "city": "",
                    "model_name": args.model_name,
                },
                timeout=args.timeout,
            )
            latency_ms = (time.time() - started) * 1000.0
            resp.raise_for_status()
            payload = resp.json()
            pred_tools = [item.get("name") for item in payload.get("tool_trace", [])]
            gold_tools = expected_tools(sample)
            rows.append(
                {
                    "index": index,
                    "query": query,
                    "gold_intent": expected_intent(sample),
                    "gold_tools": "|".join(gold_tools),
                    "pred_tools": "|".join(str(item) for item in pred_tools),
                    "tool_sequence_match": pred_tools == gold_tools,
                    "loop_success": not payload.get("metrics", {}).get("error"),
                    "repeated_tool_count": max(0, len(pred_tools) - len(set(pred_tools))),
                    "latency_ms": latency_ms,
                    "memory_hit_count": len(payload.get("memory_hits", [])),
                    "tool_call_count": len(pred_tools),
                }
            )
        except Exception as exc:
            rows.append(
                {
                    "index": index,
                    "query": query,
                    "gold_intent": expected_intent(sample),
                    "gold_tools": "|".join(expected_tools(sample)),
                    "pred_tools": "",
                    "tool_sequence_match": False,
                    "loop_success": False,
                    "repeated_tool_count": 0,
                    "latency_ms": (time.time() - started) * 1000.0,
                    "memory_hit_count": 0,
                    "tool_call_count": 0,
                    "error": str(exc),
                }
            )
    latencies = [float(row["latency_ms"]) for row in rows]
    summary = {
        "samples": len(rows),
        "tool_sequence_accuracy": sum(1 for row in rows if row["tool_sequence_match"]) / max(len(rows), 1),
        "loop_success_rate": sum(1 for row in rows if row["loop_success"]) / max(len(rows), 1),
        "avg_latency_ms": statistics.mean(latencies) if latencies else 0.0,
        "p50_latency_ms": percentile(latencies, 50),
        "p95_latency_ms": percentile(latencies, 95),
        "repeated_tool_rate": sum(1 for row in rows if row["repeated_tool_count"]) / max(len(rows), 1),
        "avg_memory_hits": statistics.mean([int(row["memory_hit_count"]) for row in rows]) if rows else 0.0,
        "avg_tool_calls": statistics.mean([int(row["tool_call_count"]) for row in rows]) if rows else 0.0,
    }
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "metrics.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out_dir / "summary.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=sorted({key for row in rows for key in row.keys()}))
        writer.writeheader()
        writer.writerows(rows)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run TravelAgent end-to-end benchmark against the API.")
    parser.add_argument("--eval_file", default="SFT/merged_test_final_with_eval_meta.json")
    parser.add_argument("--api_url", default="http://127.0.0.1:8008")
    parser.add_argument("--output_dir", default="reports/system_benchmark")
    parser.add_argument("--model_name", default="qwen3-0_6b_lora_v2_merged")
    parser.add_argument("--user_id", default="eval-user")
    parser.add_argument("--max_samples", type=int, default=20)
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()
    summary = run(args)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
