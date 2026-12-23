"""联网搜索适配器。默认使用 Bing RSS（免 API Key），也可切换 Tavily。"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from abc import ABC, abstractmethod
from urllib.parse import urlparse

import httpx

from app.core.config import Settings, settings

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


class SearchError(Exception):
    def __init__(self, reason: str = "provider_error") -> None:
        super().__init__(reason)
        self.reason = reason


def _clean_text(value: str | None) -> str:
    if not value:
        return ""
    text = re.sub(r"<[^>]+>", " ", value)
    text = html.unescape(text)
    return " ".join(text.split())


def _valid_url(url: str) -> str | None:
    try:
        parsed = urlparse(url)
        if parsed.scheme in ("http", "https") and parsed.netloc:
            return url
    except Exception:
        pass
    return None


class SearchProvider(ABC):
    @property
    @abstractmethod
    def available(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def search(self, query: str, top_k: int) -> list[dict]:
        raise NotImplementedError


class NoneSearchProvider(SearchProvider):
    @property
    def available(self) -> bool:
        return False

    async def search(self, query: str, top_k: int) -> list[dict]:
        raise SearchError("unavailable")


class BingRssSearchProvider(SearchProvider):
    def __init__(self, app_settings: Settings = settings) -> None:
        self.settings = app_settings

    @property
    def available(self) -> bool:
        return True

    async def search(self, query: str, top_k: int) -> list[dict]:
        url = f"{self.settings.search_base_url.rstrip('/')}/search"
        headers = {"User-Agent": _UA, "Accept": "application/rss+xml, application/xml, text/xml"}
        params = {"q": query, "format": "rss", "setlang": "zh-Hans"}
        try:
            async with httpx.AsyncClient(timeout=self.settings.search_timeout_seconds) as client:
                resp = await client.get(url, params=params, headers=headers, follow_redirects=True)
                resp.raise_for_status()
        except httpx.TimeoutException as exc:
            raise SearchError("timeout") from exc
        except httpx.HTTPError as exc:
            raise SearchError("provider_error") from exc

        try:
            root = ET.fromstring(resp.content)
        except ET.ParseError as exc:
            raise SearchError("provider_error") from exc

        results: list[dict] = []
        seen: set[str] = set()
        for item in root.findall(".//channel/item"):
            title = _clean_text(item.findtext("title"))
            raw_link = _clean_text(item.findtext("link"))
            link = _valid_url(raw_link)
            snippet = _clean_text(item.findtext("description"))
            if not title or not link or link in seen:
                continue
            seen.add(link)
            if len(snippet) > self.settings.search_snippet_max_chars:
                snippet = snippet[: self.settings.search_snippet_max_chars] + "…"
            results.append(
                {"index": len(results) + 1, "title": title[:200], "url": link, "snippet": snippet}
            )
            if len(results) >= top_k:
                break
        return results


class TavilySearchProvider(SearchProvider):
    def __init__(self, app_settings: Settings = settings) -> None:
        self.settings = app_settings

    @property
    def available(self) -> bool:
        return bool(self.settings.search_api_key)

    async def search(self, query: str, top_k: int) -> list[dict]:
        if not self.available:
            raise SearchError("unavailable")
        payload = {
            "api_key": self.settings.search_api_key,
            "query": query,
            "max_results": top_k,
            "search_depth": "basic",
        }
        headers = {
            "Authorization": f"Bearer {self.settings.search_api_key}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=self.settings.search_timeout_seconds) as client:
                resp = await client.post("https://api.tavily.com/search", json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException as exc:
            raise SearchError("timeout") from exc
        except Exception as exc:  # noqa: BLE001
            raise SearchError("provider_error") from exc

        results: list[dict] = []
        for item in data.get("results", []):
            link = _valid_url(str(item.get("url", "")))
            title = _clean_text(item.get("title"))
            if not link or not title:
                continue
            snippet = _clean_text(item.get("content"))
            if len(snippet) > self.settings.search_snippet_max_chars:
                snippet = snippet[: self.settings.search_snippet_max_chars] + "…"
            results.append(
                {"index": len(results) + 1, "title": title[:200], "url": link, "snippet": snippet}
            )
            if len(results) >= top_k:
                break
        return results


def get_search_provider() -> SearchProvider:
    provider = settings.search_provider.lower()
    if provider == "bing":
        return BingRssSearchProvider(settings)
    if provider == "tavily":
        tavily = TavilySearchProvider(settings)
        return tavily if tavily.available else NoneSearchProvider()
    return NoneSearchProvider()


def is_search_available() -> bool:
    return get_search_provider().available
