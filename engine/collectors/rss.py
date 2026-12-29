"""Generic RSS / Atom collector with fallback URLs for resilient fetching."""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from time import struct_time

import feedparser
import httpx

from engine.collectors.base import BaseCollector, stable_id
from engine.models import PriceSnapshot, RawItem


def _strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _struct_to_iso(st: struct_time | None) -> str | None:
    if not st:
        return None
    try:
        dt = datetime(*st[:6], tzinfo=timezone.utc)
        return dt.isoformat().replace("+00:00", "Z")
    except Exception:  # noqa: BLE001
        return None


class RSSCollector(BaseCollector):
    source_type = "rss"

    def collect(self, client: httpx.Client) -> tuple[list[RawItem], list[PriceSnapshot]]:
        urls: list[str] = [str(self.cfg["url"])]
        for fb in self.cfg.get("fallback_urls", []) or []:
            if fb:
                urls.append(str(fb))

        max_items = int(self.cfg.get("max_items", 25))
        region = str(self.cfg.get("region", "cn_global"))
        category_hint = self.cfg.get("category_hint")

        last_err: Exception | None = None
        xml_text = ""
        for candidate in urls:
            try:
                resp = client.get(candidate)
                resp.raise_for_status()
                body = resp.text
                if "<rss" in body[:1000].lower() or "<feed" in body[:1000].lower() or "<?xml" in body[:200].lower():
                    xml_text = body
                    break
                raise ValueError(f"Non-XML response from {candidate} (possible anti-bot page)")
            except Exception as exc:  # noqa: BLE001
                last_err = exc

        if not xml_text:
            raise last_err or RuntimeError("All RSS URLs failed")

        parsed = feedparser.parse(xml_text)
        items: list[RawItem] = []
        for entry in parsed.entries[:max_items]:
            title = _strip_html(str(entry.get("title", "")))
            link = str(entry.get("link", "")).strip()
            if not title or not link:
                continue
            raw_summary = str(entry.get("summary") or entry.get("description") or "")
            summary = _strip_html(raw_summary)
            content_blocks = entry.get("content") or []
            full_content = summary
            if content_blocks and isinstance(content_blocks, list):
                first = content_blocks[0]
                if isinstance(first, dict) and first.get("value"):
                    full_content = _strip_html(str(first["value"]))
            published = _struct_to_iso(entry.get("published_parsed") or entry.get("updated_parsed"))
            tags: list[str] = []
            for t in entry.get("tags") or []:
                if isinstance(t, dict) and t.get("term"):
                    tags.append(str(t["term"]))
            items.append(
                RawItem(
                    external_id=str(entry.get("id") or stable_id(self.source_id, link)),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type="rss",
                    title=title,
                    url=link,
                    summary=summary[:300],
                    content=full_content[:2500],
                    published_at=published,
                    trust_level="medium",
                    region=region,
                    category_hint=category_hint,  # type: ignore[arg-type]
                    tags=tags[:6],
                )
            )
        return items, []
