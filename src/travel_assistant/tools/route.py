from __future__ import annotations

import requests

from ..config import settings


def geocode(address: str) -> str:
    if not settings.amap_key:
        raise ValueError("AMAP_KEY 未配置，无法调用高德地图服务")
    url = "https://restapi.amap.com/v3/geocode/geo"
    resp = requests.get(url, params={"address": address, "key": settings.amap_key}, timeout=10).json()
    if resp.get("status") == "1" and resp.get("geocodes"):
        return resp["geocodes"][0]["location"]
    raise ValueError(f"无法找到地址: {address}")


def get_walking(origin: str, destination: str):
    if not settings.amap_key:
        return None
    resp = requests.get("https://restapi.amap.com/v3/direction/walking", params={"origin": origin, "destination": destination, "key": settings.amap_key}, timeout=10).json()
    if resp.get("status") == "1" and resp.get("route", {}).get("paths"):
        path = resp["route"]["paths"][0]
        return {"总时间(分钟)": int(path["duration"]) // 60, "总距离(米)": int(path["distance"])}
    return None


def get_transit(origin: str, destination: str, city_code: str):
    if not settings.amap_key:
        return None
    resp = requests.get("https://restapi.amap.com/v3/direction/transit/integrated", params={"origin": origin, "destination": destination, "city": city_code, "key": settings.amap_key}, timeout=10).json()
    if resp.get("status") == "1" and resp.get("route", {}).get("transits"):
        transit = resp["route"]["transits"][0]
        segments = []
        for seg in transit.get("segments", []):
            if "bus" in seg and seg["bus"].get("buslines"):
                busline = seg["bus"]["buslines"][0]
                segments.append(f"乘坐 {busline['name']} ({busline['departure_stop']['name']} 上车 → {busline['arrival_stop']['name']} 下车)")
            if isinstance(seg.get("walking"), dict) and "distance" in seg["walking"]:
                segments.append(f"步行 {seg['walking']['distance']} 米")
        return {"总时间(分钟)": int(transit["duration"]) // 60, "票价(元)": transit.get("cost", "未知"), "详细路线": segments}
    return None


def get_driving(origin: str, destination: str):
    if not settings.amap_key:
        return None
    resp = requests.get("https://restapi.amap.com/v3/direction/driving", params={"origin": origin, "destination": destination, "extensions": "all", "key": settings.amap_key}, timeout=10).json()
    if resp.get("status") == "1" and resp.get("route", {}).get("paths"):
        path = resp["route"]["paths"][0]
        return {"总时间(分钟)": int(path["duration"]) // 60, "总距离(米)": int(path["distance"]), "过路费(元)": path.get("tolls", "0")}
    return None


def query_routes(start_coords: str, end_place: str, city_code: str = "110000"):
    if not settings.amap_key:
        return {"步行": None, "公交": None, "驾车/打车": None, "错误": "AMAP_KEY 未配置"}
    destination = geocode(end_place)
    return {"步行": get_walking(start_coords, destination), "公交": get_transit(start_coords, destination, city_code), "驾车/打车": get_driving(start_coords, destination)}
