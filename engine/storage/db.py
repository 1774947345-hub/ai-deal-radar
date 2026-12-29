"""SQLite persistence and static JSON exporter for the React dashboard & GitHub Actions."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from engine.models import DealCard, PriceSnapshot, SourceStatus, utc_now_iso
from engine.pipeline.expiry import is_deal_expired

GRADE_RANK = {"S": 0, "A": 1, "B": 2, "C": 3}


class RadarStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS deals (
                id TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                grade TEXT NOT NULL,
                score INTEGER NOT NULL,
                category TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                notified_at TEXT,
                digest_sent_at TEXT
            );

            CREATE TABLE IF NOT EXISTS price_snapshots (
                id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL,
                product_key TEXT NOT NULL,
                app_slug TEXT NOT NULL,
                plan_slug TEXT NOT NULL,
                region_code TEXT NOT NULL,
                region_label TEXT NOT NULL,
                currency_code TEXT NOT NULL,
                local_price REAL NOT NULL,
                cny_price REAL NOT NULL,
                us_cny_price REAL,
                discount_pct REAL,
                source_url TEXT NOT NULL,
                captured_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_price_product_time
                ON price_snapshots(product_key, captured_at);

            CREATE TABLE IF NOT EXISTS source_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                source_name TEXT NOT NULL,
                source_type TEXT NOT NULL,
                ok INTEGER NOT NULL,
                items_count INTEGER NOT NULL,
                duration_ms INTEGER NOT NULL,
                error TEXT,
                checked_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS page_watches (
                page_id TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                excerpt TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def get_deal(self, deal_id: str) -> DealCard | None:
        row = self.conn.execute("SELECT payload FROM deals WHERE id = ?", (deal_id,)).fetchone()
        if not row:
            return None
        return DealCard.model_validate_json(row["payload"])

    def upsert_deal(self, card: DealCard) -> tuple[DealCard, bool]:
        """Upsert deal while preserving first_seen_at, notified_at, and merged sources.

        Returns (saved_card, is_new).
        """
        existing = self.get_deal(card.id)
        is_new = existing is None
        if existing is not None:
            seen_urls = {s.url for s in existing.sources}
            merged_sources = list(existing.sources)
            for src in card.sources:
                if src.url not in seen_urls:
                    merged_sources.append(src)
                    seen_urls.add(src.url)

            card = card.model_copy(
                update={
                    "first_seen_at": existing.first_seen_at,
                    "notified_at": existing.notified_at or card.notified_at,
                    "sources": merged_sources,
                    "source_count": len({s.source_id for s in merged_sources if s.source_id}),
                    # Keep higher verification confidence if already verified
                    "verify_status": (
                        existing.verify_status
                        if existing.verify_status == "official_verified"
                        and card.verify_status != "official_verified"
                        else card.verify_status
                    ),
                }
            )
            digest_row = self.conn.execute(
                "SELECT digest_sent_at FROM deals WHERE id = ?", (card.id,)
            ).fetchone()
            digest_sent_at = digest_row["digest_sent_at"] if digest_row else None
        else:
            digest_sent_at = None

        self.conn.execute(
            """
            INSERT INTO deals (id, payload, grade, score, category, first_seen_at, last_seen_at, notified_at, digest_sent_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                payload = excluded.payload,
                grade = excluded.grade,
                score = excluded.score,
                category = excluded.category,
                last_seen_at = excluded.last_seen_at,
                notified_at = COALESCE(deals.notified_at, excluded.notified_at)
            """,
            (
                card.id,
                card.model_dump_json(),
                card.grade,
                card.score,
                card.category,
                card.first_seen_at,
                card.last_seen_at,
                card.notified_at,
                digest_sent_at,
            ),
        )
        self.conn.commit()
        return card, is_new

    def mark_notified(self, deal_id: str, when: str | None = None) -> None:
        ts = when or utc_now_iso()
        existing = self.get_deal(deal_id)
        if existing:
            existing.notified_at = ts
            self.conn.execute(
                "UPDATE deals SET notified_at = ?, payload = ? WHERE id = ?",
                (ts, existing.model_dump_json(), deal_id),
            )
        else:
            self.conn.execute("UPDATE deals SET notified_at = ? WHERE id = ?", (ts, deal_id))
        self.conn.commit()

    def mark_digest_sent(self, deal_ids: list[str], when: str | None = None) -> None:
        if not deal_ids:
            return
        ts = when or utc_now_iso()
        self.conn.executemany(
            "UPDATE deals SET digest_sent_at = ? WHERE id = ?",
            [(ts, did) for did in deal_ids],
        )
        self.conn.commit()

    def list_deals(self, limit: int = 300, include_spam: bool = False) -> list[DealCard]:
        rows = self.conn.execute(
            "SELECT payload FROM deals ORDER BY last_seen_at DESC, score DESC LIMIT ?",
            (limit,),
        ).fetchall()
        cards: list[DealCard] = []
        for row in rows:
            card = DealCard.model_validate_json(row["payload"])
            if not include_spam and card.is_spam:
                continue
            cards.append(card)
        cards.sort(key=lambda c: (GRADE_RANK.get(c.grade, 9), -c.score, c.last_seen_at), reverse=False)
        # Keep recency priority within same grade by re-sorting nicely:
        cards.sort(key=lambda c: c.last_seen_at, reverse=True)
        cards.sort(key=lambda c: (GRADE_RANK.get(c.grade, 9), -c.score))
        return cards

    def list_pending_digest_deals(
        self,
        lookback_hours: int = 24,
        grades: tuple[str, ...] = ("A", "B"),
    ) -> list[DealCard]:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=lookback_hours)).replace(
            microsecond=0
        ).isoformat().replace("+00:00", "Z")
        placeholders = ",".join("?" for _ in grades)
        rows = self.conn.execute(
            f"""
            SELECT payload FROM deals
            WHERE digest_sent_at IS NULL
              AND grade IN ({placeholders})
              AND last_seen_at >= ?
            ORDER BY score DESC, last_seen_at DESC
            """,
            (*grades, cutoff),
        ).fetchall()
        cards = [DealCard.model_validate_json(r["payload"]) for r in rows]
        return [
            c
            for c in cards
            if not c.is_spam and not is_deal_expired(c.deadline, c.verify_status)
        ]

    def record_price_snapshots(self, snapshots: list[PriceSnapshot]) -> None:
        if not snapshots:
            return
        self.conn.executemany(
            """
            INSERT OR REPLACE INTO price_snapshots (
                id, source_id, product_key, app_slug, plan_slug,
                region_code, region_label, currency_code,
                local_price, cny_price, us_cny_price, discount_pct,
                source_url, captured_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    s.id,
                    s.source_id,
                    s.product_key,
                    s.app_slug,
                    s.plan_slug,
                    s.region_code,
                    s.region_label,
                    s.currency_code,
                    s.local_price,
                    s.cny_price,
                    s.us_cny_price,
                    s.discount_pct,
                    s.source_url,
                    s.captured_at,
                )
                for s in snapshots
            ],
        )
        self.conn.commit()

    def get_median_price(self, product_key: str) -> float | None:
        rows = self.conn.execute(
            """
            SELECT cny_price FROM price_snapshots
            WHERE product_key = ?
            ORDER BY captured_at DESC
            LIMIT 30
            """,
            (product_key,),
        ).fetchall()
        if not rows:
            return None
        prices = sorted(float(r["cny_price"]) for r in rows)
        mid = len(prices) // 2
        if len(prices) % 2 == 1:
            return prices[mid]
        return round((prices[mid - 1] + prices[mid]) / 2, 2)

    def record_source_statuses(self, statuses: list[SourceStatus]) -> None:
        if not statuses:
            return
        self.conn.executemany(
            """
            INSERT INTO source_runs (
                source_id, source_name, source_type, ok, items_count, duration_ms, error, checked_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    st.source_id,
                    st.source_name,
                    st.source_type,
                    1 if st.ok else 0,
                    st.items_count,
                    st.duration_ms,
                    st.error,
                    st.checked_at,
                )
                for st in statuses
            ],
        )
        self.conn.commit()

    def get_page_watch(self, page_id: str) -> dict[str, str] | None:
        row = self.conn.execute(
            "SELECT page_id, url, content_hash, excerpt, updated_at FROM page_watches WHERE page_id = ?",
            (page_id,),
        ).fetchone()
        if not row:
            return None
        return {
            "page_id": str(row["page_id"]),
            "url": str(row["url"]),
            "content_hash": str(row["content_hash"]),
            "excerpt": str(row["excerpt"]),
            "updated_at": str(row["updated_at"]),
        }

    def save_page_watch(self, page_id: str, url: str, content_hash: str, excerpt: str) -> None:
        self.conn.execute(
            """
            INSERT INTO page_watches (page_id, url, content_hash, excerpt, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(page_id) DO UPDATE SET
                url = excluded.url,
                content_hash = excluded.content_hash,
                excerpt = excluded.excerpt,
                updated_at = excluded.updated_at
            """,
            (page_id, url, content_hash, excerpt[:6000], utc_now_iso()),
        )
        self.conn.commit()

    def get_latest_source_statuses(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT sr.* FROM source_runs sr
            INNER JOIN (
                SELECT source_id, MAX(id) AS max_id
                FROM source_runs
                GROUP BY source_id
            ) latest ON sr.id = latest.max_id
            ORDER BY sr.source_type, sr.source_id
            """
        ).fetchall()
        return [
            {
                "source_id": r["source_id"],
                "source_name": r["source_name"],
                "source_type": r["source_type"],
                "ok": bool(r["ok"]),
                "items_count": r["items_count"],
                "duration_ms": r["duration_ms"],
                "error": r["error"],
                "checked_at": r["checked_at"],
            }
            for r in rows
        ]

    def _is_legacy_noise_card(self, card: DealCard) -> bool:
        """Filter out historical pre-fix noise records during export without deleting SQLite history."""
        if card.title.startswith("[官方直连监控已建档]"):
            return True
        is_lowb = any(s.source_id == "lowb_market_api" for s in card.sources)
        if is_lowb:
            low_title = card.title.lower()
            if any(t in low_title for t in ("套餐未标明", "free", "普号", "补差价")):
                return True
            if card.price_cny is not None and card.price_cny < 1.0:
                return True
        return False

    def purge_legacy_noise(self) -> int:
        """Remove obsolete baseline cards & sub-1-CNY lowb placeholder rows from SQLite."""
        deleted = 0
        rows = self.conn.execute("SELECT id, payload FROM deals").fetchall()
        for row in rows:
            card = DealCard.model_validate_json(row["payload"])
            if self._is_legacy_noise_card(card):
                self.conn.execute("DELETE FROM deals WHERE id = ?", (row["id"],))
                deleted += 1
        self.conn.execute(
            "DELETE FROM price_snapshots WHERE source_id = 'lowb_market_api' AND cny_price < 1.0"
        )
        self.conn.execute(
            "DELETE FROM price_snapshots WHERE source_id = 'lowb_market_api' AND ("
            "region_label LIKE '%套餐未标明%' OR lower(region_label) LIKE '%free%' "
            "OR region_label LIKE '%普号%' OR region_label LIKE '%补差价%')"
        )
        self.conn.commit()
        return deleted

    def _export_price_channel(
        self,
        where_sql: str,
        params: tuple[Any, ...],
        channel: str,
        max_products: int = 24,
    ) -> list[dict[str, Any]]:
        products = self.conn.execute(
            f"""
            SELECT product_key, source_id, app_slug, plan_slug, region_code, region_label,
                   currency_code, source_url,
                   MIN(cny_price) AS min_cny,
                   MAX(cny_price) AS max_cny,
                   AVG(cny_price) AS avg_cny,
                   MAX(captured_at) AS latest_at
            FROM price_snapshots
            WHERE {where_sql}
            GROUP BY product_key
            ORDER BY latest_at DESC, min_cny ASC
            LIMIT ?
            """,
            (*params, max_products),
        ).fetchall()
        result: list[dict[str, Any]] = []
        for p in products:
            pts = self.conn.execute(
                """
                SELECT captured_at, cny_price, local_price, us_cny_price, discount_pct
                FROM price_snapshots
                WHERE product_key = ?
                ORDER BY captured_at ASC
                LIMIT 60
                """,
                (p["product_key"],),
            ).fetchall()
            latest = pts[-1]
            # Deduplicate points falling on the exact same ISO timestamp
            dedup_pts: list[dict[str, Any]] = []
            seen_ts: set[str] = set()
            for pt in pts:
                ts_key = str(pt["captured_at"])[:16]
                if ts_key in seen_ts:
                    continue
                seen_ts.add(ts_key)
                dedup_pts.append({"date": pt["captured_at"], "cny": round(float(pt["cny_price"]), 2)})

            result.append(
                {
                    "product_key": p["product_key"],
                    "source_id": p["source_id"],
                    "channel": channel,
                    "app_slug": p["app_slug"],
                    "plan_slug": p["plan_slug"],
                    "region_code": p["region_code"],
                    "region_label": p["region_label"],
                    "currency_code": p["currency_code"],
                    "source_url": p["source_url"],
                    "latest_cny": round(float(latest["cny_price"]), 2),
                    "latest_local": round(float(latest["local_price"]), 2),
                    "us_cny_price": round(float(latest["us_cny_price"]), 2)
                    if latest["us_cny_price"] is not None
                    else None,
                    "discount_pct": round(float(latest["discount_pct"]), 1)
                    if latest["discount_pct"] is not None
                    else None,
                    "min_cny": round(float(p["min_cny"]), 2),
                    "max_cny": round(float(p["max_cny"]), 2),
                    "points": dedup_pts,
                }
            )
        return result

    def get_price_history_split(self, max_per_channel: int = 24) -> dict[str, list[dict[str, Any]]]:
        official_regions = self._export_price_channel(
            where_sql="source_id != 'lowb_market_api'",
            params=(),
            channel="official_region",
            max_products=max_per_channel,
        )
        card_shops = self._export_price_channel(
            where_sql="source_id = 'lowb_market_api' AND cny_price >= 1.0",
            params=(),
            channel="card_shop",
            max_products=max_per_channel,
        )
        return {
            "official_regions": official_regions,
            "card_shops": card_shops,
        }

    def get_price_history_export(self, max_products: int = 24) -> list[dict[str, Any]]:
        split = self.get_price_history_split(max_per_channel=max_products)
        return split["official_regions"] + split["card_shops"]

    def export_static_json(
        self,
        output_dir: Path,
        max_deals: int = 300,
        also_copy_to: Path | None = None,
    ) -> dict[str, Path]:
        output_dir.mkdir(parents=True, exist_ok=True)
        generated_at = utc_now_iso()
        self.purge_legacy_noise()
        deals = self.list_deals(limit=max_deals, include_spam=False)
        sources = self.get_latest_source_statuses()
        price_split = self.get_price_history_split()

        grade_counts = {"S": 0, "A": 0, "B": 0, "C": 0}
        cat_counts: dict[str, int] = {}
        verified_count = 0
        free_count = 0
        expired_count = 0
        for d in deals:
            # Re-normalize legacy source_count & card-shop safety on export
            d.source_count = len({s.source_id for s in d.sources if s.source_id}) or d.source_count
            if any(s.source_id in {"lowb_market_api", "priceai_channels_api"} for s in d.sources):
                d.official_url = None
                if d.score > 72:
                    d.score = 72
                    d.grade = "A"
                risk_msg = "第三方卡网存在掉车/封号/跑路风险，请优先核对质保条款并小额试单"
                if risk_msg not in d.risks:
                    d.risks = [risk_msg, *d.risks][:5]

            d.is_expired = is_deal_expired(d.deadline, d.verify_status)
            if d.is_expired:
                expired_count += 1
                continue
            grade_counts[d.grade] = grade_counts.get(d.grade, 0) + 1
            cat_counts[d.category] = cat_counts.get(d.category, 0) + 1
            if d.verify_status == "official_verified":
                verified_count += 1
            if d.is_free:
                free_count += 1

        meta = {
            "generated_at": generated_at,
            "total_deals": len(deals) - expired_count,
            "expired_count": expired_count,
            "grade_counts": grade_counts,
            "category_counts": cat_counts,
            "verified_count": verified_count,
            "free_count": free_count,
            "sources_ok": sum(1 for s in sources if s["ok"]),
            "sources_total": len(sources),
            "sources": sources,
        }

        payloads = {
            "deals.json": {
                "generated_at": generated_at,
                "total": len(deals),
                "deals": [d.model_dump() for d in deals],
            },
            "meta.json": meta,
            "price_history.json": {
                "generated_at": generated_at,
                "official_regions": price_split["official_regions"],
                "card_shops": price_split["card_shops"],
                "items": price_split["official_regions"] + price_split["card_shops"],
            },
        }

        written: dict[str, Path] = {}
        targets = [output_dir]
        if also_copy_to is not None:
            also_copy_to.mkdir(parents=True, exist_ok=True)
            targets.append(also_copy_to)

        for target in targets:
            for name, obj in payloads.items():
                path = target / name
                path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
                if target == output_dir:
                    written[name] = path

        return written
