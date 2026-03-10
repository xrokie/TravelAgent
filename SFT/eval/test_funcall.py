#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
测试基于Function Call的旅行助手
"""

import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from travel_assistant_funcall import TravelAssistantFuncCall


def test_assistant():
    print("🌍 测试基于Function Call的旅行助手")
    print("=" * 50)
    assistant = TravelAssistantFuncCall(
        user_name="测试用户",
        user_city_id="101020100",
        travel_date_range="2025-09-15",
        start_coordinates="121.472644,31.231706"
    )
    print(f"测试用户信息 - 城市ID: {assistant.user_info['city_id']}, 日期范围: {assistant.user_info['travel_date_range']}")
    print("-" * 50)
    test_cases = ["重庆怎么玩"]
    for i, test_input in enumerate(test_cases, 1):
        print(f"\n测试 {i}: {test_input}")
        print("-" * 30)
        try:
            print("处理过程:")
            response = assistant.process_user_input(test_input)
            print(f"\n最终回复: {response}")
        except Exception as e:
            print(f"❌ 测试失败: {e}")
        print()


if __name__ == "__main__":
    test_assistant()
