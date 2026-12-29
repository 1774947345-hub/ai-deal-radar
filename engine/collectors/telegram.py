"""Public Telegram channel collector using zero-auth web preview (https://t.me/s/<channel>)."""

from __future__ import annotations

import re

import httpx
from bs4 import BeautifulSoup

from engine.collectors.base import BaseCollector, stable_id
from engine.models import PriceSnapshot, RawItem


def _parse_telegram_html(
    html_text: str,
    channel: str,
    source_id: str,
    source_name: str,
    max_items: int = 15,
    region: str = "cn_global",
    category_hint: str | None = None,
) -> list[RawItem]:
    soup = BeautifulSoup(html_text, "html.parser")
    wraps = soup.select(".tgme_widget_message_wrap")
    items: list[RawItem] = []

    for wrap in reversed(wraps):
        msg = wrap.select_one(".tgme_widget_message")
        if not msg:
            continue
        post_id = str(msg.get("data-post") or "").strip()
        text_el = wrap.select_one(".tgme_widget_message_text")
        if not text_el:
            continue
        text = re.sub(r"\s+", " ", text_el.get_text(" ")).strip()
        if len(text) < 10:
            continue

        time_el = wrap.select_one("time[datetime]")
        published_at = str(time_el["datetime"]) if time_el and time_el.get("datetime") else None

        link_el = wrap.select_one("a.tgme_widget_message_date")
        post_url = (
            str(link_el["href"]).strip()
            if link_el and link_el.get("href")
            else f"https://t.me/{post_id or channel}"
        )

        # Prefer first external link inside message text as extra evidence if present
        external_url = None
        for a in text_el.select("a[href]"):
            href = str(a.get("href") or "").strip()
            if href.startswith("http") and "t.me/" not in href:
                external_url = href
                break

        first_sentence = re.split(r"[。\n！!]", text)[0].strip()
        title = (first_sentence or text)[:75]

        items.append(
            RawItem(
                external_id=post_id or stable_id(source_id, post_url),
                source_id=source_id,
                source_name=source_name,
                source_type="social_plugin",
                title=title,
                url=external_url or post_url,
                summary=text[:240],
                content=text[:2000],
                published_at=published_at,
                trust_level="medium",
                region=region,
                category_hint=category_hint,  # type: ignore[arg-type]
                tags=["Telegram", f"@{channel}"],
                extra={"telegram_post_url": post_url, "official_url": external_url}
                if external_url
                else {"telegram_post_url": post_url},
            )
        )
        if len(items) >= max_items:
            break

    return items


class TelegramChannelCollector(BaseCollector):
    source_type = "social_plugin"

    def collect(self, client: httpx.Client) -> tuple[list[RawItem], list[PriceSnapshot]]:
        channel = str(self.cfg.get("channel", "")).strip().lstrip("@")
        if not channel:
            return [], []
        max_items = int(self.cfg.get("max_items", 15))
        region = str(self.cfg.get("region", "cn_global"))
        category_hint = self.cfg.get("category_hint")

        url = f"https://t.me/s/{channel}"
        resp = client.get(url, timeout=15.0)
        resp.raise_for_status()
        items = _parse_telegram_html(
            html_text=resp.text,
            channel=channel,
            source_id=self.source_id,
            source_name=self.source_name,
            max_items=max_items,
            region=region,
            category_hint=category_hint,
        )
        return items, []
