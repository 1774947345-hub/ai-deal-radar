"""Unified OpenAI-compatible LLM extractor with rule-based fallback."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from engine.config import AppSettings
from engine.models import DealCard, RawItem, SourceRef
from engine.pipeline.dedupe import cluster_deal_id, distinct_source_count
from engine.pipeline.prefilter import (
    compute_baseline_score,
    extract_cost_info,
    guess_category,
    score_to_grade,
)

SYSTEM_PROMPT = """你是专业的「AI 羊毛与低价情报核查助手」。
你的任务是分析一条（或多条合并的）原始线索，过滤纯水帖/垃圾推广，并输出严格 JSON 对象（不要输出 Markdown 代码块）。

字段规范：
{
  "is_spam": false,
  "title": "精炼中文标题（不超过38字，直击福利内容与价格/额度）",
  "summary": "1-2句核心摘要（说清能白嫖/省多少钱、适合谁）",
  "brand": "品牌名（如 Google Gemini / 阿里云 / WorkBuddy / OpenHands）",
  "category": "必须是以下之一: activity_student | signup_daily | paid_deal | api_compute | software_promo",
  "cost_label": "如 免费 / 约 ¥35/月 / $1起",
  "is_free": true,
  "benefit": "具体权益与额度",
  "requirements": ["例如：高校教育邮箱", "新用户", "无需绑卡"],
  "needs_card": false,
  "needs_edu": false,
  "needs_kyc": false,
  "needs_vpn": false,
  "deadline": "截止日期或 null",
  "claim_steps": ["简洁步骤1", "简洁步骤2"],
  "risks": ["避坑风险点（如自动续费、数据用于训练、库存紧张、封号风险）"],
  "official_url": "官方活动直链或 null",
  "score": 0到100的整数,
  "reason": "1句评分理由"
}

评分准则：
- 85-100 (S级)：真实高价值大羊毛（如学生一年免费会员、大额免绑卡Token/算力、史低/半价以下跨区官方神价）
- 65-84 (A级)：值得立刻薅的日常福利/限免/高性价比低价订阅/新用户送大额积分
- 45-64 (B级)：一般性优惠、条件较苛刻或区域限制明显
- 0-44 (C级)：价值较低、高度疑似旧闻或纯信息参考
- 若为明显无价值的灌水帖、纯求购、纯拉群返佣广告、非AI无关内容，设 is_spam=true。
"""


def _extract_json_obj(text: str) -> dict[str, Any] | None:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not m:
            return None
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else None
        except json.JSONDecodeError:
            return None


def _build_sources(cluster: list[RawItem]) -> list[SourceRef]:
    seen: set[str] = set()
    refs: list[SourceRef] = []
    for item in cluster:
        if item.url in seen:
            continue
        seen.add(item.url)
        refs.append(
            SourceRef(
                source_id=item.source_id,
                source_name=item.source_name,
                source_type=item.source_type,
                url=item.url,
                title=item.title[:120],
                published_at=item.published_at,
                trust_level=item.trust_level,
            )
        )
    return refs


def build_rule_card(cluster: list[RawItem], rules: dict[str, Any]) -> DealCard:
    primary = cluster[0]
    cat_key, cat_label = guess_category(primary, rules)
    blob = f"{primary.title}\n{primary.summary}\n{primary.content[:800]}"
    cost_label, is_free = extract_cost_info(blob, primary.price_hint)
    sources = _build_sources(cluster)
    uniq_sources = distinct_source_count(sources)
    score = compute_baseline_score(primary, uniq_sources, rules)
    grade = score_to_grade(score, rules)

    reqs: list[str] = []
    low = blob.lower()
    needs_card = True if any(k in low for k in ["需绑卡", "绑定信用卡", "绑卡"]) else (
        False if "免绑卡" in low else None
    )
    needs_edu = True if any(k in low for k in ["学生", "edu", "高校", "教育邮箱", "sheerid"]) else None
    needs_kyc = True if any(k in low for k in ["实名", "kyc", "需审核", "认证"]) else None
    needs_vpn = True if any(k in low for k in ["外区", "美区", "土耳其", "尼日利亚", "印度", "jio", "apple id"]) else None

    if needs_card is False:
        reqs.append("免绑卡")
    elif needs_card is True:
        reqs.append("需绑卡")
    if needs_edu:
        reqs.append("学生/教育认证")
    if needs_kyc:
        reqs.append("需审核/实名")
    if needs_vpn:
        reqs.append("外区账号/网络")

    risks: list[str] = []
    if primary.extra.get("who_cannot"):
        risks.append(str(primary.extra["who_cannot"])[:160])
    for dr in primary.extra.get("default_risks", []) or []:
        dr_s = str(dr).strip()
        if dr_s and dr_s not in risks:
            risks.append(dr_s)
    for rk in primary.extra.get("rule_risks", []) or []:
        tag = f"涉及「{rk}」，请注意条款与风险"
        if tag not in risks:
            risks.append(tag)
    if primary.source_type == "price_site" and primary.extra.get("region_code") not in {None, "CN", "US"}:
        risks.append("跨区订阅需自备对应地区账号/礼品卡，留意官方风控政策")

    verify_status = "unverified"
    verify_notes = ""
    if primary.extra.get("verify_level"):
        verify_status = "official_verified"
        verify_notes = str(primary.extra["verify_level"])
    elif primary.trust_level == "verified":
        verify_status = "official_verified"
        verify_notes = f"来自已核查源：{primary.source_name}"
    elif uniq_sources >= 2:
        verify_status = "community_verified"
        verify_notes = f"多源交叉提及（{uniq_sources} 个独立来源）"

    tags = list(dict.fromkeys(t for item in cluster for t in item.tags if t))[:8]
    if primary.extra.get("discount_pct"):
        tags.append(f"省{primary.extra['discount_pct']}%")

    is_third_party_shop = bool(primary.extra.get("is_third_party_shop")) or primary.extra.get("channel") == "card_shop"
    if is_third_party_shop:
        official_url = None
    else:
        official_url = str(primary.extra.get("official_url")) if primary.extra.get("official_url") else (
            primary.url if primary.source_type == "price_site" else None
        )

    return DealCard(
        id=cluster_deal_id(primary),
        title=primary.title[:80],
        summary=(primary.summary or primary.content[:180] or primary.title)[:240],
        brand=str(primary.extra.get("brand") or primary.extra.get("app_slug") or ""),
        category=cat_key,
        category_label=cat_label,
        grade=grade,  # type: ignore[arg-type]
        score=score,
        region=primary.region,
        cost_label=cost_label,
        is_free=is_free,
        benefit=primary.summary[:160] or primary.title[:120],
        requirements=reqs,
        needs_card=needs_card,
        needs_edu=needs_edu,
        needs_kyc=needs_kyc,
        needs_vpn=needs_vpn,
        deadline=primary.deadline_hint,
        claim_steps=[],
        risks=risks[:4],
        tags=tags,
        official_url=official_url,
        primary_url=primary.url,
        verify_status=verify_status,  # type: ignore[arg-type]
        verify_notes=verify_notes,
        price_cny=primary.extra.get("price_cny"),
        baseline_cny=primary.extra.get("baseline_cny"),
        discount_pct=primary.extra.get("discount_pct"),
        sources=sources,
        source_count=uniq_sources,
        last_seen_at=primary.fetched_at,
        llm_processed=False,
    )


def enrich_card_with_llm(
    card: DealCard,
    cluster: list[RawItem],
    settings: AppSettings,
    client: httpx.Client,
) -> DealCard:
    """Call OpenAI-compatible chat completions API to extract structured fields & filter spam."""
    if not settings.llm_ready:
        return card

    cats_cfg = settings.rules.get("categories", {}) or {}
    context_lines: list[str] = []
    for idx, item in enumerate(cluster[:3], start=1):
        context_lines.append(
            f"[线索 {idx}] 来源: {item.source_name} ({item.source_type})\n"
            f"标题: {item.title}\n"
            f"链接: {item.url}\n"
            f"摘要: {item.summary}\n"
            f"正文片段: {item.content[:900]}\n"
        )
    user_prompt = "\n---\n".join(context_lines)

    endpoint = f"{settings.llm_base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.llm_model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }

    try:
        resp = client.post(endpoint, headers=headers, json=payload, timeout=35.0)
        resp.raise_for_status()
        data = resp.json()
        raw_text = str(data["choices"][0]["message"]["content"])
        parsed = _extract_json_obj(raw_text)
        if not parsed:
            print(f"[LLM Warning] Non-JSON response for '{card.title[:30]}'")
            return card
    except httpx.HTTPStatusError as exc:
        body_preview = exc.response.text[:160].replace("\n", " ")
        print(f"[LLM Error] HTTP {exc.response.status_code} from {endpoint}: {body_preview}")
        return card
    except Exception as exc:  # noqa: BLE001 - fall back to rule card cleanly
        print(f"[LLM Error] {type(exc).__name__}: {str(exc)[:160]}")
        return card

    cat_val = str(parsed.get("category") or card.category)
    valid_cats = {"activity_student", "signup_daily", "paid_deal", "api_compute", "software_promo"}
    if cat_val not in valid_cats:
        cat_val = card.category
    cat_label = str(cats_cfg.get(cat_val, {}).get("label", card.category_label))

    raw_score = parsed.get("score")
    try:
        score = max(0, min(100, int(raw_score)))
    except (TypeError, ValueError):
        score = card.score

    is_third_party_shop = any(
        item.extra.get("is_third_party_shop") or item.extra.get("channel") == "card_shop"
        for item in cluster
    )
    if is_third_party_shop:
        score = min(score, 72)
    grade = score_to_grade(score, settings.rules)

    def _opt_bool(key: str, default: bool | None) -> bool | None:
        val = parsed.get(key)
        return val if isinstance(val, bool) else default

    def _str_list(key: str, fallback: list[str], limit: int = 6) -> list[str]:
        val = parsed.get(key)
        if isinstance(val, list):
            return [str(x).strip() for x in val if str(x).strip()][:limit]
        return fallback

    merged_risks = _str_list("risks", card.risks, limit=5)
    if is_third_party_shop:
        for item in cluster:
            for dr in item.extra.get("default_risks", []) or []:
                dr_s = str(dr).strip()
                if dr_s and dr_s not in merged_risks:
                    merged_risks.insert(0, dr_s)
        merged_risks = merged_risks[:5]

    official = parsed.get("official_url")
    official_url = (
        None
        if is_third_party_shop
        else (
            str(official).strip()
            if isinstance(official, str) and str(official).startswith("http")
            else card.official_url
        )
    )

    return card.model_copy(
        update={
            "is_spam": bool(parsed.get("is_spam", False)),
            "title": str(parsed.get("title") or card.title)[:80],
            "summary": str(parsed.get("summary") or card.summary)[:260],
            "brand": str(parsed.get("brand") or card.brand)[:40],
            "category": cat_val,  # type: ignore[arg-type]
            "category_label": cat_label,
            "cost_label": str(parsed.get("cost_label") or card.cost_label)[:30],
            "is_free": bool(parsed.get("is_free", card.is_free)),
            "benefit": str(parsed.get("benefit") or card.benefit)[:180],
            "requirements": _str_list("requirements", card.requirements),
            "needs_card": _opt_bool("needs_card", card.needs_card),
            "needs_edu": _opt_bool("needs_edu", card.needs_edu),
            "needs_kyc": _opt_bool("needs_kyc", card.needs_kyc),
            "needs_vpn": _opt_bool("needs_vpn", card.needs_vpn),
            "deadline": str(parsed.get("deadline")).strip() if parsed.get("deadline") not in {None, "", "null"} else card.deadline,
            "claim_steps": _str_list("claim_steps", card.claim_steps, limit=5),
            "risks": merged_risks,
            "official_url": official_url,
            "score": score,
            "grade": grade,  # type: ignore[arg-type]
            "verify_notes": (
                f"{card.verify_notes} | AI评分: {parsed.get('reason')}"
                if parsed.get("reason")
                else card.verify_notes
            ).strip(" |"),
            "llm_processed": True,
        }
    )
