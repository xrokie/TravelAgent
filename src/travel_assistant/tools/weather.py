from __future__ import annotations

from datetime import datetime, timedelta

import requests

from ..config import settings

API_HOST = "https://nk4d92xupx.re.qweatherapi.com"


def _mock_weather_by_date_range(location: str, start_date: str, num_days: int):
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    weather_list = []
    base_temp_min = 18
    base_temp_max = 28
    weather_cycle = ["多云", "晴", "小雨", "阴"]
    for i in range(num_days):
        cur_dt = start_dt + timedelta(days=i)
        w_idx = i % len(weather_cycle)
        weather_list.append({"日期": cur_dt.strftime("%Y-%m-%d"), "日出": "06:30", "日落": "18:30", "白天天气": weather_cycle[w_idx], "夜间天气": weather_cycle[(w_idx + 1) % len(weather_cycle)], "最高温": f"{base_temp_max + (i % 3)}℃", "最低温": f"{base_temp_min + (i % 3) - 1}℃"})
    return weather_list


def get_weather_by_date_range(location: str, start_date: str, num_days: int, query_range: str = "30d"):
    if not settings.qweather_api_key:
        return _mock_weather_by_date_range(location, start_date, num_days)
    resp = requests.get(f"{API_HOST}/v7/weather/{query_range}", params={"location": location, "key": settings.qweather_api_key}, timeout=10)
    try:
        data = resp.json()
    except Exception:
        print("天气接口返回结果无法解析为 JSON")
        return []
    if "daily" not in data:
        print("未获取到天气数据:", data)
        return []
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    target_dates = [(start_dt + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(num_days)]
    weather_list = []
    for daily in data["daily"]:
        if daily["fxDate"] in target_dates:
            weather_list.append({"日期": daily["fxDate"], "日出": daily["sunrise"], "日落": daily["sunset"], "白天天气": daily["textDay"], "夜间天气": daily["textNight"], "最高温": daily["tempMax"] + "℃", "最低温": daily["tempMin"] + "℃"})
    weather_list.sort(key=lambda item: item["日期"])
    return weather_list


def get_weather_by_date(location: str, date: str, days: str = "30d"):
    weather_list = get_weather_by_date_range(location, date, 1, days)
    return weather_list[0] if weather_list else None
