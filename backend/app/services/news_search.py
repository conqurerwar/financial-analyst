import asyncio
from datetime import datetime, timezone
from typing import Any
import httpx
import yfinance as yf
from duckduckgo_search import DDGS

from app.config import get_settings
from app.schemas.report import NewsItem


def _parse_yfinance_news(ticker: str) -> list[NewsItem]:
    """Extract recent news from yfinance Ticker.news (handling v0.2.50+ nested content format)."""
    items: list[NewsItem] = []
    try:
        raw_news = yf.Ticker(ticker).news or []
    except Exception:
        return items

    for entry in raw_news[:8]:
        if not isinstance(entry, dict):
            continue
        content = entry.get("content") if isinstance(entry.get("content"), dict) else entry
        title = str(content.get("title") or "").strip()
        if not title:
            continue

        provider = content.get("provider")
        if isinstance(provider, dict):
            source = str(provider.get("displayName") or "Yahoo Finance")
        else:
            source = str(content.get("publisher") or "Yahoo Finance")

        canonical = content.get("canonicalUrl")
        click_url = content.get("clickThroughUrl")
        url = ""
        if isinstance(canonical, dict) and canonical.get("url"):
            url = str(canonical["url"])
        elif isinstance(click_url, dict) and click_url.get("url"):
            url = str(click_url["url"])
        else:
            url = str(content.get("link") or "")

        pub_date = str(content.get("pubDate") or "")
        if not pub_date and content.get("providerPublishTime"):
            try:
                ts = int(content["providerPublishTime"])
                pub_date = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
            except Exception:
                pub_date = ""
        elif pub_date:
            pub_date = pub_date[:10]

        snippet = str(content.get("summary") or content.get("description") or "").strip()
        items.append(
            NewsItem(
                title=title,
                source=source,
                published_at=pub_date or "Recent",
                url=url,
                snippet=snippet[:400],
            )
        )
    return items


def _search_ddg_news(query: str, max_results: int = 8) -> list[NewsItem]:
    """Fetch recent news via DuckDuckGo News without an API key."""
    items: list[NewsItem] = []
    try:
        with DDGS() as ddgs:
            results = list(ddgs.news(query, max_results=max_results))
        for r in results:
            title = str(r.get("title") or "").strip()
            url = str(r.get("url") or "").strip()
            if not title:
                continue
            items.append(
                NewsItem(
                    title=title,
                    source=str(r.get("source") or "Web News"),
                    published_at=str(r.get("date") or "Recent")[:10],
                    url=url,
                    snippet=str(r.get("body") or "")[:400],
                )
            )
    except Exception:
        pass
    return items


async def _search_tavily_news(query: str, api_key: str, max_results: int = 8) -> list[NewsItem]:
    """Fetch financial news using Tavily API if configured."""
    items: list[NewsItem] = []
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": api_key,
                    "query": query,
                    "topic": "news",
                    "search_depth": "basic",
                    "max_results": max_results,
                },
            )
            if resp.status_code != 200:
                return items
            data: dict[str, Any] = resp.json()
            for r in data.get("results", []):
                items.append(
                    NewsItem(
                        title=str(r.get("title") or "").strip(),
                        source="Tavily News",
                        published_at=str(r.get("published_date") or "Recent")[:10],
                        url=str(r.get("url") or ""),
                        snippet=str(r.get("content") or "")[:400],
                    )
                )
    except Exception:
        pass
    return items


async def search_company_news(company_name: str, ticker: str) -> list[NewsItem]:
    """Gather, merge, and deduplicate recent financial news for a company."""
    settings = get_settings()
    search_query = f"{company_name} financial results earnings stock news"

    yf_task = asyncio.to_thread(_parse_yfinance_news, ticker)
    if settings.tavily_api_key.strip():
        web_task = _search_tavily_news(search_query, settings.tavily_api_key.strip())
    else:
        web_task = asyncio.to_thread(_search_ddg_news, search_query, 8)

    yf_items, web_items = await asyncio.gather(yf_task, web_task)

    merged: list[NewsItem] = []
    seen_keys: set[str] = set()
    for item in web_items + yf_items:
        dedup_key = (item.url or item.title).lower().strip()
        if dedup_key and dedup_key not in seen_keys:
            seen_keys.add(dedup_key)
            merged.append(item)
    return merged[:12]
