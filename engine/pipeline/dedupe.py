"""Cross-source deduplication & clustering preserving all evidence links."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from engine.collectors.base import stable_id
from engine.models import RawItem


def _norm_title(title: str) -> str:
    t = title.lower()
    t = re.sub(r"[【】\[\]()（）:：|｜\-—_·,.，。!！?？/\\]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _title_similarity(a: str, b: str) -> float:
    na, nb = _norm_title(a), _norm_title(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    return SequenceMatcher(None, na, nb).ratio()


def distinct_source_count(items_or_refs: list) -> int:
    """Count unique upstream source_id values so same-source items never inflate multi-source trust."""
    return len({getattr(x, "source_id", "") for x in items_or_refs if getattr(x, "source_id", "")})


def cluster_items(items: list[RawItem], title_threshold: float = 0.72) -> list[list[RawItem]]:
    """Group items referring to the same deal by normalized URL or title similarity.

    Items from the same `source_id` whose `source_type == 'price_site'` are NEVER merged
    by title similarity alone, preventing distinct SKUs (e.g. Plus vs Pro) from colliding.
    """
    clusters: list[list[RawItem]] = []
    cluster_urls: list[set[str]] = []
    cluster_rep_titles: list[str] = []
    cluster_price_sources: list[set[str]] = []

    trust_rank = {"verified": 0, "high": 1, "medium": 2, "low": 3}
    ordered = sorted(
        items,
        key=lambda x: (trust_rank.get(x.trust_level, 9), -len(x.content)),
    )

    for item in ordered:
        matched_idx: int | None = None
        for idx, urls in enumerate(cluster_urls):
            if item.url in urls:
                matched_idx = idx
                break
            if item.source_type == "price_site" and item.source_id in cluster_price_sources[idx]:
                continue
            if _title_similarity(item.title, cluster_rep_titles[idx]) >= title_threshold:
                matched_idx = idx
                break
        if matched_idx is not None:
            clusters[matched_idx].append(item)
            cluster_urls[matched_idx].add(item.url)
            if item.source_type == "price_site":
                cluster_price_sources[matched_idx].add(item.source_id)
        else:
            clusters.append([item])
            cluster_urls.append({item.url})
            cluster_rep_titles.append(item.title)
            cluster_price_sources.append({item.source_id} if item.source_type == "price_site" else set())

    return clusters


def cluster_deal_id(primary: RawItem) -> str:
    """Stable ID anchored to official/normalized URL or normalized title."""
    canonical = primary.extra.get("official_url") or primary.url
    return stable_id(canonical, _norm_title(primary.title)[:60])
