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

    def _collect_v2ex_json(self, client: httpx.Client, url: str) -> list[RawItem]:
        max_items = int(self.cfg.get("max_items", 25))
        region = str(self.cfg.get("region", "cn"))
        category_hint = self.cfg.get("category_hint")

        resp = client.get(url, headers={"Accept": "application/json"}, timeout=15.0)
        resp.raise_for_status()
        rows = resp.json()
        if not isinstance(rows, list):
            raise ValueError("V2EX API did not return a JSON list")

        items: list[RawItem] = []
        for row in rows[:max_items]:
            if not isinstance(row, dict):
                continue
            title = str(row.get("title", "")).strip()
            link = str(row.get("url", "")).strip()
            if not title or not link:
                continue
            content = _strip_html(str(row.get("content") or row.get("content_rendered") or ""))
            created = row.get("created")
            published = (
                datetime.fromtimestamp(int(created), tz=timezone.utc).isoformat().replace("+00:00", "Z")
                if created
                else None
            )
            items.append(
                RawItem(
                    external_id=str(row.get("id") or stable_id(self.source_id, link)),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type="rss",
                    title=title,
                    url=link,
                    summary=content[:300] or title,
                    content=content[:2500] or title,
                    published_at=published,
                    trust_level="medium",
                    region=region,
                    category_hint=category_hint,  # type: ignore[arg-type]
                    tags=["V2EX"],
                )
            )
        return items

    def _collect_jina_markdown_links(self, client: httpx.Client, url: str) -> list[RawItem]:
        max_items = int(self.cfg.get("max_items", 25))
        region = str(self.cfg.get("region", "cn_global"))
        category_hint = self.cfg.get("category_hint")
        jina_url = f"https://r.jina.ai/{url}"
        resp = client.get(jina_url, headers={"Accept": "text/plain"}, timeout=20.0)
        resp.raise_for_status()
        body = resp.text

        # Parse markdown links targeting linux.do/t/topic/... or general forum topic paths
        items: list[RawItem] = []
        seen: set[str] = set()
        for m in re.finditer(r"\[([^\]]{6,140})\]\((https?://[^)\s]+)\)", body):
            title = m.group(1).strip()
            link = m.group(2).strip()
            if link in seen:
                continue
            if "linux.do" in url and "/t/" not in link:
                continue
            seen.add(link)
            items.append(
                RawItem(
                    external_id=stable_id(self.source_id, link),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type="rss",
                    title=title,
                    url=link,
                    summary=title,
                    content=title,
                    trust_level="medium",
                    region=region,
                    category_hint=category_hint,  # type: ignore[arg-type]
                    tags=["Linux.do", "Jina代理"] if "linux.do" in url else ["社区论坛"],
                )
            )
            if len(items) >= max_items:
                break
        if not items:
            raise ValueError(f"Jina markdown fallback yielded no links from {url}")
        return items

    def _collect_hn_algolia(self, client: httpx.Client, url: str) -> list[RawItem]:
        max_items = int(self.cfg.get("max_items", 20))
        region = str(self.cfg.get("region", "global"))
        category_hint = self.cfg.get("category_hint", "api_compute")

        resp = client.get(url, headers={"Accept": "application/json"}, timeout=15.0)
        resp.raise_for_status()
        payload = resp.json()
        hits = payload.get("hits", []) if isinstance(payload, dict) else []

        items: list[RawItem] = []
        for hit in hits[:max_items]:
            if not isinstance(hit, dict):
                continue
            title = str(hit.get("title") or "").strip()
            oid = str(hit.get("objectID") or "").strip()
            link = str(hit.get("url") or (f"https://news.ycombinator.com/item?id={oid}" if oid else "")).strip()
            if not title or not link:
                continue
            pts = hit.get("points") or 0
            comments = hit.get("num_comments") or 0
            summary = f"HN {pts} points / {comments} comments"
            items.append(
                RawItem(
                    external_id=oid or stable_id(self.source_id, link),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type="rss",
                    title=title,
                    url=link,
                    summary=summary,
                    content=str(hit.get("story_text") or summary)[:1200],
                    published_at=str(hit.get("created_at") or "") or None,
                    trust_level="medium",
                    region=region,
                    category_hint=category_hint,  # type: ignore[arg-type]
                    tags=["Hacker News"],
                )
            )
        return items

    def collect(self, client: httpx.Client) -> tuple[list[RawItem], list[PriceSnapshot]]:
        parser_mode = str(self.cfg.get("parser", "rss")).strip()
        if parser_mode == "v2ex_json":
            return self._collect_v2ex_json(client, str(self.cfg["url"])), []
        if parser_mode == "hn_algolia":
            return self._collect_hn_algolia(client, str(self.cfg["url"])), []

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
            # Optional r.jina.ai fallback for Cloudflare-protected forums like linux.do
            jina_target = str(self.cfg.get("jina_fallback_url", "")).strip()
            if jina_target:
                return self._collect_jina_markdown_links(client, jina_target), []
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
