from __future__ import annotations

from typing import Any, Dict, List

import requests

from ..config import settings


def web_search_travel(query: str, limit: int = 5) -> Dict[str, Any]:
    """Pluggable online search tool for travel information.

    The tool intentionally fails closed when no provider key is configured, so the
    assistant does not fabricate "online" results.
    """

    query = (query or "").strip()
    if not query:
        return {"status": "error", "error": "query 不能为空", "results": []}
    if not settings.search_api_key:
        return {
            "status": "unavailable",
            "error": "联网搜索未配置 SEARCH_API_KEY",
            "results": [],
        }

    provider = settings.search_provider.lower()
    if provider == "tavily":
        return _search_tavily(query, limit)
    if provider == "serper":
        return _search_serper(query, limit)
    if provider == "brave":
        return _search_brave(query, limit)
    return {"status": "error", "error": f"未知搜索 provider: {settings.search_provider}", "results": []}


def _search_tavily(query: str, limit: int) -> Dict[str, Any]:
    url = settings.search_api_url or "https://api.tavily.com/search"
    resp = requests.post(
        url,
        json={
            "api_key": settings.search_api_key,
            "query": query,
            "max_results": limit,
            "search_depth": "basic",
            "include_answer": False,
        },
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    return {
        "status": "success",
        "provider": "tavily",
        "results": [
            {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "snippet": item.get("content", ""),
            }
            for item in data.get("results", [])[:limit]
        ],
    }


def _search_serper(query: str, limit: int) -> Dict[str, Any]:
    url = settings.search_api_url or "https://google.serper.dev/search"
    resp = requests.post(
        url,
        headers={"X-API-KEY": settings.search_api_key, "Content-Type": "application/json"},
        json={"q": query, "num": limit},
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    return {
        "status": "success",
        "provider": "serper",
        "results": [
            {
                "title": item.get("title", ""),
                "url": item.get("link", ""),
                "snippet": item.get("snippet", ""),
            }
            for item in data.get("organic", [])[:limit]
        ],
    }


def _search_brave(query: str, limit: int) -> Dict[str, Any]:
    url = settings.search_api_url or "https://api.search.brave.com/res/v1/web/search"
    resp = requests.get(
        url,
        headers={"X-Subscription-Token": settings.search_api_key},
        params={"q": query, "count": limit},
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    web_results: List[Dict[str, Any]] = data.get("web", {}).get("results", [])
    return {
        "status": "success",
        "provider": "brave",
        "results": [
            {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "snippet": item.get("description", ""),
            }
            for item in web_results[:limit]
        ],
    }
