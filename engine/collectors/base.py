"""Collector interface and shared HTTP helpers."""

from __future__ import annotations

import hashlib
import time
from abc import ABC, abstractmethod
from typing import Any

import httpx

from engine.models import PriceSnapshot, RawItem, SourceStatus

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; AIDealRadar/0.1; "
        "+https://github.com/example/ai-deal-radar)"
    ),
    "Accept": "application/json, application/xml, text/xml, text/html;q=0.9, */*;q=0.8",
}


def stable_id(*parts: str) -> str:
    joined = "|".join(p.strip() for p in parts if p is not None)
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()[:16]


def build_http_client(timeout: float = 20.0, proxy: str = "") -> httpx.Client:
    kwargs: dict[str, Any] = {
        "timeout": httpx.Timeout(timeout),
        "headers": DEFAULT_HEADERS,
        "follow_redirects": True,
    }
    if proxy:
        kwargs["proxy"] = proxy
    return httpx.Client(**kwargs)


class CollectResult:
    def __init__(
        self,
        status: SourceStatus,
        items: list[RawItem] | None = None,
        price_snapshots: list[PriceSnapshot] | None = None,
    ) -> None:
        self.status = status
        self.items = items or []
        self.price_snapshots = price_snapshots or []


class BaseCollector(ABC):
    source_type: str = "generic"

    def __init__(self, cfg: dict[str, Any], proxy: str = "") -> None:
        self.cfg = cfg
        self.proxy = proxy
        self.source_id = str(cfg.get("id", self.source_type))
        self.source_name = str(cfg.get("name", self.source_id))

    @abstractmethod
    def collect(self, client: httpx.Client) -> tuple[list[RawItem], list[PriceSnapshot]]:
        raise NotImplementedError

    def run(self, client: httpx.Client) -> CollectResult:
        started = time.perf_counter()
        try:
            items, snapshots = self.collect(client)
            elapsed = int((time.perf_counter() - started) * 1000)
            return CollectResult(
                status=SourceStatus(
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type=self.source_type,
                    ok=True,
                    items_count=len(items),
                    duration_ms=elapsed,
                ),
                items=items,
                price_snapshots=snapshots,
            )
        except Exception as exc:  # noqa: BLE001 - single source failure must never abort run
            elapsed = int((time.perf_counter() - started) * 1000)
            return CollectResult(
                status=SourceStatus(
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type=self.source_type,
                    ok=False,
                    items_count=0,
                    duration_ms=elapsed,
                    error=f"{type(exc).__name__}: {str(exc)[:220]}",
                ),
                items=[],
                price_snapshots=[],
            )
