"""Collector for structured GitHub JSON deal feeds."""

from __future__ import annotations

import re
from typing import Any

import httpx

from engine.collectors.base import BaseCollector, stable_id
from engine.models import PriceSnapshot, RawItem


def _infer_category_from_text(text: str) -> str | None:
    low = text.lower()
    if any(k in low for k in ["token", "api", "云算力", "服务器", "gpu", "cloudpc"]):
        return "api_compute"
    if any(k in low for k in ["学生", "edu", "student", "认证", "代金券", "阿里云", "百炼"]):
        return "activity_student"
    if any(k in low for k in ["每日", "每天", "签到", "积分", "新用户"]):
        return "signup_daily"
    if any(k in low for k in ["会员", "订阅", "低价", "折扣", "plus", "pro"]):
        return "paid_deal"
    return None


def _extract_source_url(text: str) -> str | None:
    m = re.search(r"来源：(https?://\S+)", text)
    return m.group(1).rstrip(").,;，。；") if m else None


class GitHubFeedCollector(BaseCollector):
    source_type = "github_feed"

    def collect(self, client: httpx.Client) -> tuple[list[RawItem], list[PriceSnapshot]]:
        url = str(self.cfg["url"])
        parser = str(self.cfg.get("parser", "generic"))
        max_items = int(self.cfg.get("max_items", 50))
        trust_level = str(self.cfg.get("trust_level", "medium"))
        region = str(self.cfg.get("region", "cn_global"))

        resp = client.get(url)
        resp.raise_for_status()
        payload = resp.json()

        if parser == "narusaka_deals":
            return self._parse_narusaka(payload, max_items, trust_level, region), []
        if parser == "daily_manuals":
            return self._parse_daily_manuals(payload, max_items, trust_level, region), []
        if parser == "yangmao_intel":
            return self._parse_yangmao_intel(payload, max_items, trust_level, region), []
        return self._parse_generic(payload, max_items, trust_level, region), []

    def _parse_narusaka(
        self, payload: Any, max_items: int, trust_level: str, region: str
    ) -> list[RawItem]:
        items: list[RawItem] = []
        if not isinstance(payload, list):
            return items
        for row in payload[:max_items]:
            if not isinstance(row, dict):
                continue
            title = str(row.get("title", "")).strip()
            link = str(row.get("url", "")).strip()
            if not title or not link:
                continue
            detail = str(row.get("detail", "")).strip()
            desc = str(row.get("desc", "")).strip()
            note = str(row.get("note", "")).strip()
            tags = [str(t) for t in row.get("tags", []) if t]
            cat_str = str(row.get("cat", ""))
            if cat_str:
                tags.append(cat_str)
            origin_url = _extract_source_url(detail)
            items.append(
                RawItem(
                    external_id=str(row.get("id") or stable_id(self.source_id, link, title)),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type="github_feed",
                    title=title,
                    url=link,
                    summary=" | ".join(p for p in [desc, note] if p),
                    content=detail or desc,
                    published_at=str(row.get("date") or row.get("added") or "") or None,
                    trust_level=trust_level,
                    region=region,
                    category_hint=_infer_category_from_text(f"{cat_str} {title} {desc}"),  # type: ignore[arg-type]
                    tags=tags,
                    deadline_hint=str(row.get("deadline") or "") or None,
                    extra={"community_origin_url": origin_url} if origin_url else {},
                )
            )
        return items

    def _parse_daily_manuals(
        self, payload: Any, max_items: int, trust_level: str, region: str
    ) -> list[RawItem]:
        items: list[RawItem] = []
        deals = payload.get("deals", []) if isinstance(payload, dict) else []
        for row in deals[:max_items]:
            if not isinstance(row, dict):
                continue
            title = str(row.get("title", "")).strip()
            brand = str(row.get("brand", "")).strip()
            link = str(row.get("official_url", "")).strip()
            if not title or not link:
                continue
            benefit = str(row.get("benefit", "")).strip()
            tier = str(row.get("tier", "")).strip()
            verify_level = str(row.get("verify_level", "")).strip()
            who_cannot = str(row.get("who_cannot", "")).strip()
            display_title = f"{brand}: {title}" if brand and brand not in title else title
            content_parts = [
                f"福利内容：{benefit}" if benefit else "",
                f"评级参考：{tier}" if tier else "",
                f"核查记录：{verify_level}" if verify_level else "",
                f"限制与避坑：{who_cannot}" if who_cannot else "",
            ]
            items.append(
                RawItem(
                    external_id=str(row.get("id") or stable_id(self.source_id, link, display_title)),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type="github_feed",
                    title=display_title,
                    url=link,
                    summary=benefit or tier,
                    content="\n".join(p for p in content_parts if p),
                    published_at=str(row.get("episode_date") or payload.get("updated_at") or "") or None,
                    trust_level=trust_level,
                    region=region,
                    category_hint=_infer_category_from_text(f"{display_title} {benefit}"),  # type: ignore[arg-type]
                    tags=[t for t in [brand, tier.split("·")[0].strip() if tier else ""] if t],
                    deadline_hint=str(row.get("deadline") or row.get("deadline_label") or "") or None,
                    extra={
                        "brand": brand,
                        "official_url": link,
                        "verify_level": verify_level,
                        "who_cannot": who_cannot,
                    },
                )
            )
        return items

    def _parse_yangmao_intel(
        self, payload: Any, max_items: int, trust_level: str, region: str
    ) -> list[RawItem]:
        items: list[RawItem] = []
        if not isinstance(payload, list):
            return items
        for row in payload[:max_items]:
            if not isinstance(row, dict):
                continue
            title = str(row.get("title", "")).strip()
            link = str(row.get("link", "")).strip()
            if not title or not link:
                continue
            cat = str(row.get("cat", "")).strip()
            value = str(row.get("value", "")).strip()
            cond = str(row.get("cond", "")).strip()
            verify = str(row.get("verify", "")).strip()
            items.append(
                RawItem(
                    external_id=stable_id(self.source_id, link, title),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type="github_feed",
                    title=title,
                    url=link,
                    summary=" | ".join(p for p in [value[:160], cond] if p),
                    content="\n".join(p for p in [value, f"条件：{cond}" if cond else "", verify] if p),
                    published_at=str(row.get("time") or "") or None,
                    trust_level=trust_level,
                    region=region,
                    category_hint=_infer_category_from_text(f"{cat} {title} {value}"),  # type: ignore[arg-type]
                    tags=[t for t in [cat, str(row.get("source", "")).strip()] if t],
                    deadline_hint=str(row.get("deadline") or "") or None,
                    extra={"verify_note": verify},
                )
            )
        return items

    def _parse_generic(
        self, payload: Any, max_items: int, trust_level: str, region: str
    ) -> list[RawItem]:
        rows = payload if isinstance(payload, list) else payload.get("items", payload.get("deals", []))
        items: list[RawItem] = []
        if not isinstance(rows, list):
            return items
        for row in rows[:max_items]:
            if not isinstance(row, dict):
                continue
            title = str(row.get("title") or row.get("name") or "").strip()
            link = str(row.get("url") or row.get("link") or "").strip()
            if not title or not link:
                continue
            desc = str(row.get("summary") or row.get("desc") or row.get("description") or "").strip()
            items.append(
                RawItem(
                    external_id=str(row.get("id") or stable_id(self.source_id, link, title)),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type="github_feed",
                    title=title,
                    url=link,
                    summary=desc[:240],
                    content=desc,
                    trust_level=trust_level,
                    region=region,
                )
            )
        return items
