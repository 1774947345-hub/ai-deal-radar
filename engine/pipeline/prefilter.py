"""Rule-based pre-filtering, URL normalization, category guessing, and baseline scoring."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from engine.models import CategoryKey, RawItem

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "spm",
    "fbclid",
    "gclid",
}


def normalize_url(url: str) -> str:
    try:
        parsed = urlparse(url.strip())
        query = [(k, v) for k, v in parse_qsl(parsed.query) if k.lower() not in TRACKING_PARAMS]
        clean_path = parsed.path.rstrip("/") or "/"
        return urlunparse(
            (parsed.scheme.lower() or "https", parsed.netloc.lower(), clean_path, "", urlencode(query), "")
        )
    except Exception:  # noqa: BLE001
        return url.strip()


def match_keywords(text: str, keywords: list[str]) -> list[str]:
    low = text.lower()
    return [kw for kw in keywords if kw.lower() in low]


def guess_category(item: RawItem, rules: dict[str, Any]) -> tuple[CategoryKey, str]:
    cats = rules.get("categories", {}) or {}
    if item.category_hint and item.category_hint in cats:
        return item.category_hint, str(cats[item.category_hint].get("label", item.category_hint))

    blob = f"{item.title} {item.summary} {' '.join(item.tags)}".lower()
    best_cat: CategoryKey = "activity_student"
    best_hits = 0
    for key, cfg in cats.items():
        kws = [str(k).lower() for k in cfg.get("keywords", [])]
        hits = sum(1 for kw in kws if kw in blob)
        if hits > best_hits:
            best_hits = hits
            best_cat = key  # type: ignore[assignment]
    label = str(cats.get(best_cat, {}).get("label", best_cat))
    return best_cat, label


def rule_prefilter(items: list[RawItem], rules: dict[str, Any]) -> list[RawItem]:
    include_kws = [str(k) for k in rules.get("include_keywords", [])]
    exclude_kws = [str(k) for k in rules.get("exclude_keywords", [])]
    risk_kws = [str(k) for k in rules.get("risk_keywords", [])]

    kept: list[RawItem] = []
    for item in items:
        item.url = normalize_url(item.url)
        blob = f"{item.title} {item.summary} {item.content[:400]}"

        if exclude_kws and match_keywords(blob, exclude_kws):
            continue

        # Verified/high-trust curated AI feeds pass without strict keyword match
        if item.trust_level not in {"verified", "high"} and item.source_type != "price_site":
            if include_kws and not match_keywords(blob, include_kws):
                continue

        risks = match_keywords(blob, risk_kws)
        if risks:
            item.extra.setdefault("rule_risks", risks[:5])
        kept.append(item)
    return kept


def extract_cost_info(text: str, price_hint: float | None = None) -> tuple[str, bool]:
    low = text.lower()
    if price_hint is not None and price_hint > 0:
        return f"约 ¥{round(price_hint, 1)}", False
    if any(k in low for k in ["免绑卡", "免费", "0元", "白嫖", "free tier", "限免"]):
        if any(k in low for k in ["付费", "首充", "$1/月", "月付"]):
            return "免费/低价可选", True
        return "免费", True
    m = re.search(r"([¥$€]\s?\d+(?:\.\d{1,2})?)", text)
    if m:
        return m.group(1), False
    return "待核实", False


def compute_baseline_score(
    item: RawItem,
    source_count: int,
    rules: dict[str, Any],
) -> int:
    score = 48
    if item.trust_level == "verified":
        score += 18
    elif item.trust_level == "high":
        score += 12

    if source_count >= 2:
        score += min(15, (source_count - 1) * 7)

    blob = f"{item.title} {item.summary} {item.content[:500]}".lower()
    # High-value deal signals
    if any(k in blob for k in ["学生", "edu", "student", "jio", "阿里云", "300元", "$100", "1,000 积分", "1000 积分"]):
        score += 14
    if any(k in blob for k in ["免绑卡", "官方直链", "每日免费", "每日重置", "workbuddy", "史低"]):
        score += 10
    if any(k in blob for k in ["免费", "白嫖", "限免", "free"]):
        score += 6

    # Price discount bonus
    discount = item.extra.get("discount_pct")
    price_alerts = rules.get("price_alerts", {}) or {}
    if isinstance(discount, (int, float)):
        if discount >= float(price_alerts.get("region_discount_s_pct", 45)):
            score += 30
        elif discount >= float(price_alerts.get("region_discount_a_pct", 25)):
            score += 18

    # Penalties for friction/risks
    if any(k in blob for k in ["需审核", "数据共享", "封号", "黑卡", "aff", "返利"]):
        score -= 8
    if any(k in blob for k in ["抢完为止", "无保障", "库存靠抢"]):
        score -= 4

    # Cap third-party card-shop deals so they never outrank official S-grade perks
    if item.extra.get("is_third_party_shop") or item.extra.get("channel") == "card_shop":
        score = min(score, 72)

    return max(0, min(100, int(score)))


def score_to_grade(score: int, rules: dict[str, Any]) -> str:
    cfg = rules.get("scoring", {}) or {}
    if score >= int(cfg.get("s_threshold", 82)):
        return "S"
    if score >= int(cfg.get("a_threshold", 65)):
        return "A"
    if score >= int(cfg.get("b_threshold", 45)):
        return "B"
    return "C"
