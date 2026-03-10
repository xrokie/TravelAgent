#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SFT_ROOT = Path(__file__).resolve().parent


def split_dataset(input_file: Path, train_file: Path, test_file: Path) -> None:
    with input_file.open('r', encoding='utf-8') as file:
        data = json.load(file)

    print("开始划分数据集...")
    print(f"原始数据总量: {len(data)}条")
    grouped_data = defaultdict(list)
    for item in data:
        workflow = item['工作流']
        ask = item['是否追问']
        if workflow == 1:
            key = '旅行规划（不需要反问）' if ask == '否' else '旅行规划（需要反问）'
        elif workflow == 2:
            key = '问路（不需要反问）' if ask == '否' else '问路（需要反问）'
        elif workflow == 3:
            key = '查询酒店（不需要反问）' if ask == '否' else '查询酒店（需要反问）'
        elif workflow == 4:
            key = '旅行相关'
        elif workflow == 5:
            key = '拒答'
        else:
            key = f'未知工作流{workflow}'
        grouped_data[key].append(item)

    print("\n原始数据统计:")
    print("=" * 50)
    for key, items in grouped_data.items():
        print(f"{key}: {len(items)}条")

    random.seed(42)
    train_data = []
    test_data = []
    train_stats = {}
    test_stats = {}
    for key, items in grouped_data.items():
        random.shuffle(items)
        train_size = int(len(items) * 0.8)
        train_items = items[:train_size]
        test_items = items[train_size:]
        train_data.extend(train_items)
        test_data.extend(test_items)
        train_stats[key] = len(train_items)
        test_stats[key] = len(test_items)

    random.shuffle(train_data)
    random.shuffle(test_data)
    with train_file.open('w', encoding='utf-8') as file:
        json.dump(train_data, file, ensure_ascii=False, indent=2)
    with test_file.open('w', encoding='utf-8') as file:
        json.dump(test_data, file, ensure_ascii=False, indent=2)

    print("\n数据集划分完成!")
    print("=" * 50)
    print(f"训练集: {len(train_data)}条 -> {train_file}")
    print(f"测试集: {len(test_data)}条 -> {test_file}")
    print("\n划分比例验证:")
    print("-" * 30)
    for key in sorted(train_stats.keys()):
        total = train_stats[key] + test_stats[key]
        train_ratio = train_stats[key] / total * 100
        test_ratio = test_stats[key] / total * 100
        print(f"{key}: 训练集 {train_ratio:.1f}%, 测试集 {test_ratio:.1f}%")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="按工作流分层划分训练集和测试集")
    parser.add_argument('--input-file', type=Path, default=PROJECT_ROOT / 'travel_assistant_dataset_20260304_232000.json')
    parser.add_argument('--train-file', type=Path, default=PROJECT_ROOT / 'travel_assistant_train_dataset.json')
    parser.add_argument('--test-file', type=Path, default=PROJECT_ROOT / 'travel_assistant_test_dataset.json')
    return parser.parse_args()


if __name__ == '__main__':
    args = parse_args()
    split_dataset(args.input_file, args.train_file, args.test_file)
