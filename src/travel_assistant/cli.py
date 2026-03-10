from __future__ import annotations

from .assistant import TravelAssistantFuncCall


def main() -> None:
    print("欢迎使用智能旅行助手！")
    print("我可以帮您：")
    print("1. 制定旅行计划")
    print("2. 查询路线")
    print("3. 推荐酒店和查看评价")
    print("4. 回答旅行相关问题")
    print()

    user_name = input("请输入您的姓名（默认：旅行者）：").strip() or "旅行者"
    user_city_input = input("请输入您所在的城市（默认：北京）：").strip() or "北京"
    city_id_map = {
        "北京": "101010100",
        "上海": "101020100",
        "广州": "101280101",
        "深圳": "101280601",
        "杭州": "101210101",
        "南京": "101190101",
    }
    user_city_id = city_id_map.get(user_city_input, "101010100")
    travel_range = input("请输入出发日期范围（默认：2025-09-15~2025-10-05）：").strip() or "2025-09-15~2025-10-05"
    start_coords = input("请输入起点坐标（默认：116.481028,39.989643）：").strip() or "116.481028,39.989643"
    assistant = TravelAssistantFuncCall(
        user_name=user_name,
        user_city_id=user_city_id,
        travel_date_range=travel_range,
        start_coordinates=start_coords,
    )

    print("输入 'quit' 或 'exit' 退出")
    print()
    while True:
        try:
            user_input = input("您: ").strip()
            if user_input.lower() in ["quit", "exit", "退出", "再见"]:
                print("感谢使用旅行助手，祝您旅途愉快！")
                break
            if not user_input:
                continue
            response = assistant.process_user_input(user_input)
            print()
            print(f"助手: {response}")
            print()
            print("-" * 50)
        except KeyboardInterrupt:
            print()
            print("感谢使用旅行助手，祝您旅途愉快！")
            break
        except Exception as exc:
            print()
            print(f"出现错误: {exc}")
            print("请重新输入您的问题。")
