"""Collectors for AI subscription price comparison platforms (PriceAI, lowb, etc.)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import httpx

from engine.collectors.base import BaseCollector, stable_id
from engine.models import PriceSnapshot, RawItem


CARD_SHOP_NOISE_TERMS = ("套餐未标明", "free", "普号", "补差价")
CARD_SHOP_RISK_TEXT = "第三方卡网存在掉车/封号/跑路风险，请优先核对质保条款并小额试单"


class PriceSiteCollector(BaseCollector):
    source_type = "price_site"

    def collect(self, client: httpx.Client) -> tuple[list[RawItem], list[PriceSnapshot]]:
        parser = str(self.cfg.get("parser", "priceai_official_regions"))
        if parser == "priceai_official_regions":
            return self._collect_priceai_official_regions(client)
        if parser == "priceai_api":
            return self._collect_priceai_api(client)
        if parser == "lowb_catalog":
            return self._collect_lowb_catalog(client)
        return self._collect_generic_json(client)

    def _collect_priceai_official_regions(
        self, client: httpx.Client
    ) -> tuple[list[RawItem], list[PriceSnapshot]]:
        url = str(self.cfg["url"])
        watch_apps = {str(a).lower() for a in self.cfg.get("watch_apps", ["chatgpt", "claude", "gemini", "grok"])}
        min_discount_pct = float(self.cfg.get("min_discount_pct", 20))

        resp = client.get(url)
        resp.raise_for_status()
        payload = resp.json()
        rows = payload.get("rows", []) if isinstance(payload, dict) else []
        fx_date = (
            payload.get("fx", {}).get("date")
            if isinstance(payload, dict) and isinstance(payload.get("fx"), dict)
            else None
        )
        captured_at = (
            str(payload.get("generatedAt"))
            if isinstance(payload, dict) and payload.get("generatedAt")
            else datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        )

        # Group available rows by (appSlug, planSlug)
        grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            if not isinstance(row, dict):
                continue
            if row.get("status") != "available":
                continue
            app_slug = str(row.get("appSlug", "")).lower()
            plan_slug = str(row.get("planSlug", "")).lower()
            cny_price = row.get("cnyPrice")
            if not app_slug or not plan_slug or cny_price is None:
                continue
            if watch_apps and app_slug not in watch_apps:
                continue
            grouped[(app_slug, plan_slug)].append(row)

        items: list[RawItem] = []
        snapshots: list[PriceSnapshot] = []
        date_bucket = (fx_date or captured_at[:10])

        for (app_slug, plan_slug), plan_rows in grouped.items():
            us_row = next((r for r in plan_rows if r.get("countryCode") == "US"), None)
            us_cny = float(us_row["cnyPrice"]) if us_row else None
            sorted_rows = sorted(plan_rows, key=lambda r: float(r["cnyPrice"]))
            cheapest_rows = sorted_rows[:3]

            # Record top 3 cheapest + US baseline as snapshots for trend tracking
            record_set = list(cheapest_rows)
            if us_row and us_row not in record_set:
                record_set.append(us_row)

            for r in record_set:
                cc = str(r.get("countryCode", ""))
                cny = round(float(r["cnyPrice"]), 2)
                discount_pct = (
                    round((1.0 - cny / us_cny) * 100, 1)
                    if us_cny and us_cny > 0 and cc != "US"
                    else 0.0
                )
                product_key = f"{app_slug}:{plan_slug}:{cc}"
                snapshots.append(
                    PriceSnapshot(
                        id=stable_id(self.source_id, product_key, date_bucket),
                        source_id=self.source_id,
                        product_key=product_key,
                        app_slug=app_slug,
                        plan_slug=plan_slug,
                        region_code=cc,
                        region_label=str(r.get("countryLabel") or cc),
                        currency_code=str(r.get("currencyCode") or ""),
                        local_price=float(r.get("priceValue") or 0),
                        cny_price=cny,
                        us_cny_price=round(us_cny, 2) if us_cny else None,
                        discount_pct=discount_pct if cc != "US" else None,
                        source_url=str(r.get("sourceUrl") or ""),
                        captured_at=captured_at,
                    )
                )

            best = cheapest_rows[0]
            best_cny = round(float(best["cnyPrice"]), 2)
            discount = (
                round((1.0 - best_cny / us_cny) * 100, 1)
                if us_cny and us_cny > 0
                else 0.0
            )
            if us_cny and discount < min_discount_pct:
                continue

            raw_title = str(best.get("rawTitle") or f"{app_slug.title()} {plan_slug}")
            best_country = str(best.get("countryLabel") or best.get("countryCode"))
            top3_desc = " / ".join(
                f"{r.get('countryLabel', r.get('countryCode'))} ¥{round(float(r['cnyPrice']), 1)}"
                for r in cheapest_rows
            )
            us_text = f"（美区约 ¥{round(us_cny, 1)}，省 {discount}%）" if us_cny else ""
            title = f"{raw_title} 低价区：{best_country}约 ¥{best_cny}/期"
            if us_cny and discount > 0:
                title += f"（省 {discount}%）"

            items.append(
                RawItem(
                    external_id=stable_id(self.source_id, app_slug, plan_slug, str(best.get("countryCode"))),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type="price_site",
                    title=title,
                    url=str(best.get("sourceUrl") or "https://priceai.cc"),
                    summary=f"App Store 跨区最低 Top3：{top3_desc}{us_text}",
                    content=(
                        f"产品：{raw_title} ({app_slug} / {plan_slug})\n"
                        f"最低地区：{best_country} ({best.get('priceText', '')} ≈ ¥{best_cny})\n"
                        f"美区参考：¥{round(us_cny, 2) if us_cny else '未知'}\n"
                        f"Top 3 低价区：{top3_desc}\n"
                        f"汇率日期：{fx_date or captured_at[:10]}\n"
                        "提醒：外区 App Store 订阅通常需要对应地区 Apple ID、礼品卡或当地支付方式。"
                    ),
                    published_at=captured_at,
                    trust_level="verified",
                    region="global",
                    category_hint="paid_deal",
                    tags=["低价区", app_slug, best_country, "App Store"],
                    price_hint=best_cny,
                    currency_hint="CNY",
                    extra={
                        "app_slug": app_slug,
                        "plan_slug": plan_slug,
                        "region_code": best.get("countryCode"),
                        "price_cny": best_cny,
                        "baseline_cny": round(us_cny, 2) if us_cny else None,
                        "discount_pct": discount if us_cny else None,
                        "official_url": str(best.get("sourceUrl") or ""),
                        "channel": "official_region",
                        "is_third_party_shop": False,
                    },
                )
            )

        return items, snapshots

    def _collect_priceai_api(self, client: httpx.Client) -> tuple[list[RawItem], list[PriceSnapshot]]:
        base_url = str(self.cfg.get("base_url", "https://priceai.cc")).rstrip("/")
        fallback_url = str(self.cfg.get("fallback_url", "https://priceai.dev")).rstrip("/")
        max_items = int(self.cfg.get("max_items", 40))
        watch_keywords = [str(k).lower() for k in self.cfg.get("watch_keywords", [])]

        last_err: Exception | None = None
        payload: Any = None
        used_base = base_url

        for candidate in [base_url, fallback_url]:
            for endpoint in [
                "/api/offers?stock=in_stock&sort=price_asc&limit=40",
                "/api/offers?limit=40",
                "/api/offers",
            ]:
                try:
                    resp = client.get(
                        f"{candidate}{endpoint}",
                        headers={"Accept": "application/json"},
                        timeout=14.0,
                    )
                    if resp.status_code == 200 and "json" in resp.headers.get("content-type", "").lower():
                        payload = resp.json()
                        used_base = candidate
                        break
                except Exception as exc:  # noqa: BLE001
                    last_err = exc
            if payload is not None:
                break

        if payload is None:
            # Optional lowb.cc public catalog fallback if configured
            lowb_url = str(self.cfg.get("lowb_fallback_url", "")).strip()
            if lowb_url:
                return self._collect_lowb_catalog(client, override_url=lowb_url)
            if last_err:
                raise last_err
            raise RuntimeError("PriceAI API endpoints returned non-JSON or empty response")

        rows = (
            payload
            if isinstance(payload, list)
            else payload.get("offers")
            or payload.get("products")
            or payload.get("items")
            or payload.get("data")
            or []
        )
        if not isinstance(rows, list):
            return [], []

        items: list[RawItem] = []
        for row in rows[: max_items * 3]:
            if not isinstance(row, dict):
                continue
            title = str(
                row.get("sourceTitle")
                or row.get("title")
                or row.get("name")
                or row.get("productName")
                or ""
            ).strip()
            if not title:
                continue
            if watch_keywords and not any(k in title.lower() for k in watch_keywords):
                continue
            price = row.get("price") or row.get("listedPrice") or row.get("minPrice") or row.get("priceCny")
            price_val: float | None = None
            if price is not None:
                try:
                    price_val = float(price)
                except (TypeError, ValueError):
                    price_val = None
            link = str(row.get("url") or row.get("buyUrl") or row.get("href") or f"{used_base}/channels").strip()
            merchant = str(
                row.get("sourceStoreName")
                or row.get("sourceName")
                or row.get("merchantName")
                or row.get("merchant")
                or row.get("shopName")
                or ""
            ).strip()
            stock = row.get("stockCount")
            parts = [p for p in [
                f"渠道：{merchant}" if merchant else "",
                f"报价：¥{price_val}" if price_val is not None else "",
                f"库存：{stock}" if stock is not None else "",
            ] if p]
            summary = " | ".join(parts) if parts else f"来自 PriceAI 卡网雷达 ({used_base})"
            items.append(
                RawItem(
                    external_id=str(row.get("id") or stable_id(self.source_id, title, link)),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type="price_site",
                    title=f"[PriceAI] {title}" + (f" ¥{round(price_val, 2)}" if price_val is not None else ""),
                    url=link if link.startswith("http") else f"{used_base}{link}",
                    summary=summary,
                    content=summary,
                    trust_level="medium",
                    region="cn_global",
                    category_hint="paid_deal",
                    tags=["卡网比价", "PriceAI", "第三方卡网"],
                    price_hint=round(price_val, 2) if price_val is not None else None,
                    currency_hint=str(row.get("currency") or "CNY"),
                    extra={
                        "price_cny": round(price_val, 2) if price_val is not None else None,
                        "merchant": merchant,
                        "official_url": None,
                        "is_third_party_shop": True,
                        "channel": "card_shop",
                        "default_risks": [CARD_SHOP_RISK_TEXT],
                    },
                )
            )
            if len(items) >= max_items:
                break

        return items, []

    def _collect_lowb_catalog(
        self, client: httpx.Client, override_url: str = ""
    ) -> tuple[list[RawItem], list[PriceSnapshot]]:
        url = override_url or str(self.cfg.get("url", "https://lowb.cc/api/v1/public/catalog"))
        max_items = int(self.cfg.get("max_items", 30))
        watch_keywords = [str(k).lower() for k in self.cfg.get("watch_keywords", [])]

        resp = client.get(url, headers={"Accept": "application/json"}, timeout=15.0)
        resp.raise_for_status()
        payload = resp.json()

        rows = (
            payload
            if isinstance(payload, list)
            else payload.get("categories")
            or payload.get("items")
            or payload.get("products")
            or payload.get("data")
            or []
        )
        if isinstance(rows, dict):
            rows = rows.get("categories") or rows.get("items") or list(rows.values())
        if not isinstance(rows, list):
            return [], []

        items: list[RawItem] = []
        snapshots: list[PriceSnapshot] = []
        now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        date_bucket = now_iso[:10]

        for row in rows:
            if not isinstance(row, dict):
                continue
            name = str(row.get("name") or row.get("title") or row.get("label") or row.get("code") or "").strip()
            if not name:
                continue
            blob = f"{name} {row.get('code', '')} {row.get('platform_key', '')} {row.get('group', '')}".lower()
            if watch_keywords and not any(k in blob for k in watch_keywords):
                continue
            if any(term in name.lower() for term in CARD_SHOP_NOISE_TERMS):
                continue

            min_price = (
                row.get("min_price")
                or row.get("warranty_min_price")
                or row.get("lowestPrice")
                or row.get("minPrice")
                or row.get("price")
            )
            price_val: float | None = None
            if min_price is not None:
                try:
                    price_val = float(min_price)
                except (TypeError, ValueError):
                    price_val = None

            if price_val is None or price_val < 1.0:
                continue

            code = str(row.get("code") or row.get("slug") or row.get("id") or stable_id(name))
            best = row.get("best_offer") if isinstance(row.get("best_offer"), dict) else {}
            best_product_id = best.get("product_id")
            detail_url = (
                f"https://lowb.cc/products/{best_product_id}"
                if best_product_id
                else f"https://lowb.cc/?category={code}"
            )
            in_stock = row.get("in_stock_count") or row.get("offerCount") or row.get("count")
            median_price = row.get("median_price") or row.get("medianPrice")
            warranty_min = row.get("warranty_min_price")
            delta_pct = row.get("trend_delta_pct")

            parts = [f"lowb.cc 有货最低 ¥{round(price_val, 2)}"]
            if warranty_min:
                parts.append(f"质保最低 ¥{round(float(warranty_min), 2)}")
            if median_price:
                parts.append(f"中位价 ¥{round(float(median_price), 2)}")
            if in_stock:
                parts.append(f"在售 {in_stock} 个")
            if best.get("shop_name"):
                parts.append(f"最低小店：{best['shop_name']}")
            if isinstance(delta_pct, (int, float)) and delta_pct != 0:
                direction = "涨" if delta_pct > 0 else "降"
                parts.append(f"近7日{direction} {abs(round(float(delta_pct), 1))}%")
            summary = " · ".join(parts)

            items.append(
                RawItem(
                    external_id=stable_id(self.source_id, code),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type="price_site",
                    title=f"[卡网低价] {name} 最低 ¥{round(price_val, 2)}",
                    url=detail_url,
                    summary=summary,
                    content=summary,
                    published_at=now_iso,
                    trust_level="medium",
                    region="cn_global",
                    category_hint="paid_deal",
                    tags=["卡网比价", "lowb.cc", "第三方卡网", str(row.get("platform_key") or "")][:4],
                    price_hint=round(price_val, 2),
                    currency_hint="CNY",
                    extra={
                        "price_cny": round(price_val, 2),
                        "baseline_cny": round(float(median_price), 2) if median_price else None,
                        "discount_pct": (
                            round((1 - price_val / float(median_price)) * 100, 1)
                            if median_price and float(median_price) > price_val
                            else None
                        ),
                        "official_url": None,
                        "is_third_party_shop": True,
                        "channel": "card_shop",
                        "default_risks": [CARD_SHOP_RISK_TEXT],
                    },
                )
            )
            snapshots.append(
                PriceSnapshot(
                    id=stable_id(self.source_id, code, date_bucket),
                    source_id=self.source_id,
                    product_key=f"lowb:{code}:CN",
                    app_slug=str(row.get("platform_key") or "market"),
                    plan_slug=code,
                    region_code="CN",
                    region_label=name[:24],
                    currency_code="CNY",
                    local_price=round(price_val, 2),
                    cny_price=round(price_val, 2),
                    us_cny_price=round(float(median_price), 2) if median_price else None,
                    discount_pct=(
                        round((1 - price_val / float(median_price)) * 100, 1)
                        if median_price and float(median_price) > price_val
                        else None
                    ),
                    source_url=detail_url,
                    captured_at=now_iso,
                )
            )
            # Also ingest built-in 7-day trend points so sparklines render immediately!
            trend_7d = row.get("trend_7d")
            if isinstance(trend_7d, list):
                for pt in trend_7d:
                    if not isinstance(pt, dict):
                        continue
                    pt_price = pt.get("min_price") or pt.get("price") or pt.get("median_price")
                    pt_date = str(pt.get("day") or pt.get("date") or pt.get("ts") or "")
                    if pt_price is None or not pt_date:
                        continue
                    try:
                        pt_val = round(float(pt_price), 2)
                    except (TypeError, ValueError):
                        continue
                    snapshots.append(
                        PriceSnapshot(
                            id=stable_id(self.source_id, code, pt_date[:10]),
                            source_id=self.source_id,
                            product_key=f"lowb:{code}:CN",
                            app_slug=str(row.get("platform_key") or "market"),
                            plan_slug=code,
                            region_code="CN",
                            region_label=name[:24],
                            currency_code="CNY",
                            local_price=pt_val,
                            cny_price=pt_val,
                            us_cny_price=round(float(median_price), 2) if median_price else None,
                            source_url=detail_url,
                            captured_at=f"{pt_date[:10]}T00:00:00Z" if len(pt_date) == 10 else pt_date,
                        )
                    )
            if len(items) >= max_items:
                break

        return items, snapshots

    def _collect_generic_json(self, client: httpx.Client) -> tuple[list[RawItem], list[PriceSnapshot]]:
        url = str(self.cfg["url"])
        resp = client.get(url)
        resp.raise_for_status()
        payload = resp.json()
        rows = payload if isinstance(payload, list) else payload.get("items", payload.get("data", []))
        items: list[RawItem] = []
        if not isinstance(rows, list):
            return items, []
        for row in rows[:30]:
            if not isinstance(row, dict):
                continue
            title = str(row.get("title") or row.get("name") or "").strip()
            link = str(row.get("url") or row.get("link") or url).strip()
            if not title:
                continue
            items.append(
                RawItem(
                    external_id=str(row.get("id") or stable_id(self.source_id, title, link)),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type="price_site",
                    title=title,
                    url=link,
                    summary=str(row.get("summary") or row.get("desc") or "")[:240],
                    content=str(row.get("summary") or row.get("desc") or ""),
                    region="cn_global",
                    category_hint="paid_deal",
                )
            )
        return items, []
