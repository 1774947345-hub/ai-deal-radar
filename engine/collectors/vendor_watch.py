"""Official vendor promo/student page change watcher.

Detects meaningful text updates on major AI/cloud vendors' official activity pages
(e.g., Aliyun 300 CNY student voucher, Bailian free quota, Tencent Cloud campus,
Google Gemini student offer). Supports optional r.jina.ai fallback for JS-rendered pages.
"""

from __future__ import annotations

import difflib
import hashlib
import re
from typing import Any

import httpx

from engine.collectors.base import BaseCollector, stable_id
from engine.models import PriceSnapshot, RawItem, utc_now_iso

PROMO_SIGNAL_KEYWORDS = [
    "300元",
    "代金券",
    "使用券",
    "优惠券",
    "免费",
    "限免",
    "学生",
    "高校",
    "校园",
    "新用户",
    "token",
    "额度",
    "补贴",
    "活动",
    "free",
    "student",
    "credit",
    "offer",
]


def _extract_readable_text(body: str) -> str:
    text = body
    if "<html" in body[:500].lower() or "<div" in body[:1500].lower() or "<script" in body[:1500].lower():
        extracted = ""
        try:
            import trafilatura

            extracted = trafilatura.extract(body) or ""
        except Exception:  # noqa: BLE001
            extracted = ""

        if len(extracted.strip()) < 80:
            try:
                from bs4 import BeautifulSoup

                soup = BeautifulSoup(body, "html.parser")
                for tag in soup(["script", "style", "noscript", "svg"]):
                    tag.decompose()
                extracted = soup.get_text("\n")
            except Exception:  # noqa: BLE001
                extracted = re.sub(r"<[^>]+>", "\n", body)
        text = extracted

    # Normalize lines & remove purely volatile noise (timestamps, pure numbers)
    lines: list[str] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if len(line) < 4:
            continue
        if re.fullmatch(r"[\d\-/:.年月日时分秒\s]+", line):
            continue
        if line in seen:
            continue
        seen.add(line)
        lines.append(line)
    return "\n".join(lines)[:6000]


def _compute_hash(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text).strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]


def compute_added_diff(old_text: str, new_text: str, max_chars: int = 800) -> str:
    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    diff = difflib.unified_diff(old_lines, new_lines, lineterm="", n=0)
    added = [
        line[1:].strip()
        for line in diff
        if line.startswith("+") and not line.startswith("+++") and len(line[1:].strip()) >= 4
    ]
    return "\n".join(added)[:max_chars]


class VendorWatchCollector(BaseCollector):
    source_type = "vendor_watch"

    def __init__(self, cfg: dict[str, Any], proxy: str = "", store: Any = None) -> None:
        super().__init__(cfg, proxy=proxy)
        self.store = store

    def _fetch_page_text(self, url: str, client: httpx.Client) -> tuple[str, str]:
        use_jina = bool(self.cfg.get("use_jina_fallback", True))
        text = ""
        mode = "direct"

        try:
            resp = client.get(url, timeout=15.0)
            if resp.status_code == 200:
                text = _extract_readable_text(resp.text)
        except Exception:  # noqa: BLE001
            text = ""

        # JS-rendered cloud promo pages often return minimal static HTML (< 160 chars)
        if len(text) < 160 and use_jina:
            jina_url = f"https://r.jina.ai/{url}"
            try:
                jresp = client.get(
                    jina_url,
                    headers={"Accept": "text/plain"},
                    timeout=20.0,
                )
                if jresp.status_code == 200:
                    jtext = _extract_readable_text(jresp.text)
                    if len(jtext) > len(text):
                        text = jtext
                        mode = "jina_markdown"
            except Exception:  # noqa: BLE001
                pass

        return text, mode

    def collect(self, client: httpx.Client) -> tuple[list[RawItem], list[PriceSnapshot]]:
        url = str(self.cfg["url"]).strip()
        brand = str(self.cfg.get("brand", self.source_name))
        region = str(self.cfg.get("region", "cn"))
        category_hint = self.cfg.get("category_hint", "activity_student")
        min_diff_chars = int(self.cfg.get("min_diff_chars", 24))

        page_text, fetch_mode = self._fetch_page_text(url, client)
        if len(page_text) < 40:
            raise ValueError("Official page returned insufficient readable text (likely JS/bot gated)")

        new_hash = _compute_hash(page_text)
        prev = self.store.get_page_watch(self.source_id) if self.store else None

        # Always persist latest snapshot when store is attached
        if self.store and prev is None:
            self.store.save_page_watch(self.source_id, url, new_hash, page_text)
            # Emit one clean baseline card so the official entry is visible immediately
            hits = [kw for kw in PROMO_SIGNAL_KEYWORDS if kw.lower() in page_text.lower()][:6]
            return [
                RawItem(
                    external_id=stable_id(self.source_id, "baseline"),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type="vendor_watch",
                    title=f"[官方直连监控已建档] {self.source_name}",
                    url=url,
                    summary=f"已建立官方活动页基线（抓取方式：{fetch_mode}），后续页面出现新增福利/券额变动将自动推送。",
                    content=page_text[:1500],
                    published_at=utc_now_iso(),
                    trust_level="verified",
                    region=region,
                    category_hint=category_hint,  # type: ignore[arg-type]
                    tags=["官方直连", brand, "首次建档"] + hits[:3],
                    extra={"brand": brand, "official_url": url, "fetch_mode": fetch_mode},
                )
            ], []

        if prev and prev["content_hash"] == new_hash:
            return [], []

        old_text = prev["excerpt"] if prev else ""
        added = compute_added_diff(old_text, page_text)
        if self.store:
            self.store.save_page_watch(self.source_id, url, new_hash, page_text)

        if len(added) < min_diff_chars:
            return [], []

        hits = [kw for kw in PROMO_SIGNAL_KEYWORDS if kw.lower() in added.lower()]
        summary = f"检测到官方活动页内容更新（新增 {len(added)} 字"
        if hits:
            summary += f"，命中关键词：{', '.join(hits[:5])}"
        summary += "）。"

        return [
            RawItem(
                external_id=stable_id(self.source_id, new_hash),
                source_id=self.source_id,
                source_name=self.source_name,
                source_type="vendor_watch",
                title=f"[官方页变动] {self.source_name}",
                url=url,
                summary=summary,
                content=f"[新增内容片段]\n{added}\n\n[页面预览]\n{page_text[:1000]}",
                published_at=utc_now_iso(),
                trust_level="verified",
                region=region,
                category_hint=category_hint,  # type: ignore[arg-type]
                tags=["官方变动", brand] + hits[:4],
                extra={
                    "brand": brand,
                    "official_url": url,
                    "fetch_mode": fetch_mode,
                    "diff_added_chars": len(added),
                },
            )
        ], []
