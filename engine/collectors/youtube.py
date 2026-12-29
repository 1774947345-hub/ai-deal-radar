"""YouTube channel collector via public Atom RSS + optional transcript extraction.

Automatically falls back to title + description when transcript fetching is blocked
(e.g. on datacenter IPs in GitHub Actions) or disabled for a video.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from time import struct_time
from typing import Any

import feedparser
import httpx

from engine.collectors.base import BaseCollector, stable_id
from engine.models import PriceSnapshot, RawItem


def _extract_video_id(url: str) -> str | None:
    m = re.search(r"(?:v=|youtu\.be/|/shorts/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


def _fetch_transcript_text(video_id: str, preferred_lang: str = "zh") -> str:
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        return ""

    langs = [preferred_lang, "zh-Hans", "zh-CN", "zh-Hant", "en"]
    dedup_langs: list[str] = []
    for lang in langs:
        if lang and lang not in dedup_langs:
            dedup_langs.append(lang)

    try:
        api = YouTubeTranscriptApi()
        if hasattr(api, "fetch"):
            fetched = api.fetch(video_id, languages=dedup_langs)
            text = " ".join(getattr(seg, "text", "") for seg in fetched)
        else:
            fetched = YouTubeTranscriptApi.get_transcript(video_id, languages=dedup_langs)
            text = " ".join(seg.get("text", "") for seg in fetched if isinstance(seg, dict))
        return re.sub(r"\s+", " ", text).strip()[:3000]
    except Exception:  # noqa: BLE001 - graceful fallback to RSS title+summary
        return ""


def _struct_to_iso(st: struct_time | None) -> str | None:
    if not st:
        return None
    try:
        return datetime(*st[:6], tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
    except Exception:  # noqa: BLE001
        return None


def _extract_channel_id_from_html(html_text: str) -> str | None:
    patterns = [
        r'https://www\.youtube\.com/feeds/videos\.xml\?channel_id=(UC[A-Za-z0-9_-]{20,})',
        r'"externalId"\s*:\s*"(UC[A-Za-z0-9_-]{20,})"',
        r'itemprop="channelId"\s+content="(UC[A-Za-z0-9_-]{20,})"',
    ]
    for pat in patterns:
        m = re.search(pat, html_text)
        if m:
            return m.group(1)
    return None


def _resolve_channel_id(cfg: dict[str, Any], client: httpx.Client) -> str:
    channel_id = str(cfg.get("channel_id", "")).strip()
    if channel_id and not channel_id.startswith("UCxxx"):
        return channel_id

    handle = str(cfg.get("handle", "")).strip()
    if not handle:
        return ""
    if not handle.startswith("@"):
        handle = f"@{handle}"
    page_url = f"https://www.youtube.com/{handle}"
    resp = client.get(page_url, timeout=15.0)
    resp.raise_for_status()
    return _extract_channel_id_from_html(resp.text) or ""


class YouTubeCollector(BaseCollector):
    source_type = "youtube"

    def collect(self, client: httpx.Client) -> tuple[list[RawItem], list[PriceSnapshot]]:
        channel_id = _resolve_channel_id(self.cfg, client)
        if not channel_id:
            handle_hint = self.cfg.get("handle") or self.cfg.get("channel_id") or self.source_id
            raise ValueError(f"Could not resolve YouTube channel_id for {handle_hint}")

        feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
        max_items = int(self.cfg.get("max_items", 5))
        fetch_transcript = bool(self.cfg.get("fetch_transcript", True))
        preferred_lang = str(self.cfg.get("language", "zh"))
        category_hint = self.cfg.get("category_hint")

        resp = client.get(feed_url)
        resp.raise_for_status()
        parsed = feedparser.parse(resp.text)

        items: list[RawItem] = []
        for entry in parsed.entries[:max_items]:
            title = str(entry.get("title", "")).strip()
            link = str(entry.get("link", "")).strip()
            if not title or not link:
                continue
            description = str(entry.get("summary") or "").strip()
            video_id = str(entry.get("yt_videoid") or _extract_video_id(link) or "")
            transcript = ""
            if fetch_transcript and video_id:
                transcript = _fetch_transcript_text(video_id, preferred_lang)

            content_parts = [description]
            if transcript:
                content_parts.append(f"\n[字幕摘要]\n{transcript}")
            full_content = "\n".join(p for p in content_parts if p).strip()

            items.append(
                RawItem(
                    external_id=video_id or stable_id(self.source_id, link),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type="youtube",
                    title=title,
                    url=link,
                    summary=description[:300] or title,
                    content=full_content[:3500],
                    published_at=_struct_to_iso(entry.get("published_parsed")),
                    trust_level="medium",
                    region="cn" if preferred_lang.startswith("zh") else "global",
                    category_hint=category_hint,  # type: ignore[arg-type]
                    tags=["YouTube", "视频线索"] + (["含字幕"] if transcript else ["仅标题简介"]),
                    extra={"video_id": video_id, "has_transcript": bool(transcript)},
                )
            )
        return items, []
