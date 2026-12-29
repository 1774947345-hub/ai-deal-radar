"""Verification layer for high-value (S/A) deals: direct official page check + optional web search."""

from __future__ import annotations

import re

import httpx

from engine.config import AppSettings
from engine.models import DealCard

EXPIRED_HINTS = [
    "活动已结束",
    "已过期",
    "no longer available",
    "offer has ended",
    "expired",
    "page not found",
    "404 not found",
]


def _extract_page_text(html_body: str) -> str:
    try:
        import trafilatura

        extracted = trafilatura.extract(html_body)
        if extracted:
            return re.sub(r"\s+", " ", extracted).strip()[:2000]
    except Exception:  # noqa: BLE001
        pass

    try:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html_body, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        return re.sub(r"\s+", " ", soup.get_text(" ")).strip()[:2000]
    except Exception:  # noqa: BLE001
        return re.sub(r"<[^>]+>", " ", html_body)[:1200]


def _search_official_url(query: str, settings: AppSettings, client: httpx.Client) -> tuple[str | None, str]:
    if settings.search_provider == "tavily" and settings.tavily_api_key:
        try:
            resp = client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": settings.tavily_api_key,
                    "query": query,
                    "max_results": 3,
                    "search_depth": "basic",
                },
                timeout=12.0,
            )
            resp.raise_for_status()
            results = resp.json().get("results", [])
            if results:
                first = results[0]
                return str(first.get("url") or ""), str(first.get("content") or "")[:240]
        except Exception:  # noqa: BLE001
            return None, ""

    if settings.search_provider == "brave" and settings.brave_api_key:
        try:
            resp = client.get(
                "https://api.search.brave.com/res/v1/web/search",
                params={"q": query, "count": 3},
                headers={"X-Subscription-Token": settings.brave_api_key},
                timeout=12.0,
            )
            resp.raise_for_status()
            results = resp.json().get("web", {}).get("results", [])
            if results:
                first = results[0]
                return str(first.get("url") or ""), str(first.get("description") or "")[:240]
        except Exception:  # noqa: BLE001
            return None, ""

    return None, ""


def verify_deal(card: DealCard, settings: AppSettings, client: httpx.Client) -> DealCard:
    """Only runs extra network checks on S/A deals that are not yet officially verified."""
    if card.is_spam or card.grade not in {"S", "A"}:
        return card
    if card.verify_status == "official_verified":
        return card

    target_url = card.official_url or card.primary_url
    notes_parts = [card.verify_notes] if card.verify_notes else []

    # 1. Direct page reachability + expiry check
    try:
        resp = client.get(target_url, timeout=10.0)
        if resp.status_code == 200:
            snippet = _extract_page_text(resp.text)
            low = snippet.lower()
            hit_expired = next((h for h in EXPIRED_HINTS if h in low), None)
            if hit_expired:
                notes_parts.append(f"原页疑似失效/过期（命中「{hit_expired}」）")
                return card.model_copy(
                    update={
                        "verify_status": "suspect",
                        "verify_notes": " | ".join(notes_parts),
                        "score": max(0, card.score - 25),
                        "grade": "C" if card.score - 25 < 45 else "B",
                    }
                )
            notes_parts.append("目标链接可直达访问 (HTTP 200)")
            new_status = "official_verified" if card.official_url else "community_verified"
            return card.model_copy(
                update={
                    "verify_status": new_status,
                    "verify_notes": " | ".join(notes_parts),
                }
            )
        if resp.status_code in {404, 410}:
            notes_parts.append(f"目标页面返回 HTTP {resp.status_code}，可能已失效")
            return card.model_copy(
                update={
                    "verify_status": "suspect",
                    "verify_notes": " | ".join(notes_parts),
                    "score": max(0, card.score - 20),
                }
            )
    except Exception:  # noqa: BLE001
        pass

    # 2. Optional web search verification if configured
    if settings.search_provider in {"tavily", "brave"}:
        found_url, found_snippet = _search_official_url(f"{card.brand} {card.title} official", settings, client)
        if found_url:
            notes_parts.append(f"搜索核验线索: {found_snippet[:100]}")
            return card.model_copy(
                update={
                    "official_url": card.official_url or found_url,
                    "verify_status": "community_verified",
                    "verify_notes": " | ".join(notes_parts),
                }
            )

    return card
