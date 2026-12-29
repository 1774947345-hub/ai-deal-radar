"""Main orchestration runner: collect -> prefilter -> dedupe -> LLM -> verify -> store -> notify."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from engine.collectors import build_collectors, build_http_client
from engine.config import AppSettings
from engine.models import DealCard, SourceStatus
from engine.notifiers.feishu import FeishuNotifier
from engine.pipeline.dedupe import cluster_items
from engine.pipeline.expiry import is_deal_expired
from engine.pipeline.llm_extract import build_rule_card, enrich_card_with_llm
from engine.pipeline.prefilter import rule_prefilter, score_to_grade
from engine.pipeline.verify import verify_deal
from engine.storage import RadarStore


@dataclass
class RunReport:
    raw_count: int = 0
    prefiltered_count: int = 0
    clusters_count: int = 0
    saved_count: int = 0
    new_s_alerts: list[DealCard] = field(default_factory=list)
    statuses: list[SourceStatus] = field(default_factory=list)
    price_snapshots_count: int = 0
    exported_files: dict[str, Path] = field(default_factory=dict)


def run_collection(
    settings: AppSettings,
    store: RadarStore,
    send_instant_alerts: bool = True,
    export_to_web_public: bool = True,
) -> RunReport:
    report = RunReport()
    collectors = build_collectors(settings.sources, proxy=settings.http_proxy, store=store)
    all_raw = []
    all_snapshots = []

    with build_http_client(timeout=20.0, proxy=settings.http_proxy) as client:
        for collector in collectors:
            res = collector.run(client)
            report.statuses.append(res.status)
            all_raw.extend(res.items)
            all_snapshots.extend(res.price_snapshots)

        store.record_source_statuses(report.statuses)
        store.record_price_snapshots(all_snapshots)
        report.price_snapshots_count = len(all_snapshots)
        report.raw_count = len(all_raw)

        # Rule prefilter
        filtered = rule_prefilter(all_raw, settings.rules)
        report.prefiltered_count = len(filtered)

        # Cross-source dedupe clustering
        threshold = float(settings.rules.get("dedupe", {}).get("title_similarity_threshold", 0.72))
        clusters = cluster_items(filtered, title_threshold=threshold)
        report.clusters_count = len(clusters)

        # Enrich, verify & save
        llm_budget = settings.llm_max_items_per_run
        drop_alert_pct = float(settings.rules.get("price_alerts", {}).get("drop_alert_pct", 12))

        for cluster in clusters:
            card = build_rule_card(cluster, settings.rules)

            # Check historical price drop bonus for price_site items
            primary = cluster[0]
            if primary.source_type == "price_site" and primary.extra.get("app_slug"):
                key = f"{primary.extra['app_slug']}:{primary.extra['plan_slug']}:{primary.extra.get('region_code', '')}"
                median = store.get_median_price(key)
                if median and card.price_cny and card.price_cny < median * (1 - drop_alert_pct / 100):
                    drop = round((1 - card.price_cny / median) * 100, 1)
                    card.tags.append(f"较中位降{drop}%")
                    new_score = min(100, card.score + 12)
                    if primary.extra.get("is_third_party_shop") or primary.extra.get("channel") == "card_shop":
                        new_score = min(new_score, 72)
                    card.score = new_score
                    card.grade = score_to_grade(card.score, settings.rules)  # type: ignore[arg-type]

            # Skip redundant LLM calls for deals already AI-processed in SQLite (saves ~90% tokens)
            existing_deal = store.get_deal(card.id)
            already_llm_done = bool(existing_deal and existing_deal.llm_processed)

            if settings.llm_ready and llm_budget > 0 and not already_llm_done:
                card = enrich_card_with_llm(card, cluster, settings, client)
                llm_budget -= 1
            elif already_llm_done and existing_deal is not None:
                # Preserve previous AI-extracted structured fields while merging new sources
                card = existing_deal.model_copy(
                    update={
                        "sources": card.sources,
                        "source_count": max(existing_deal.source_count, card.source_count),
                        "last_seen_at": card.last_seen_at,
                    }
                )

            if card.is_spam:
                continue

            card = verify_deal(card, settings, client)
            card.is_expired = is_deal_expired(card.deadline, card.verify_status)
            saved_card, is_new = store.upsert_deal(card)
            report.saved_count += 1

            if (
                is_new
                and saved_card.grade == "S"
                and not saved_card.notified_at
                and not saved_card.is_expired
            ):
                report.new_s_alerts.append(saved_card)

        # Instant S-grade alerts
        if send_instant_alerts and report.new_s_alerts:
            notifier = FeishuNotifier(
                webhook_url=settings.feishu_webhook_url,
                secret=settings.feishu_webhook_secret,
                dashboard_url=settings.dashboard_url,
                dry_run=settings.dry_run,
            )
            for alert_card in report.new_s_alerts:
                if notifier.send_instant_alert(alert_card, client):
                    if not settings.dry_run and notifier.configured:
                        store.mark_notified(alert_card.id)

    export_max = int(settings.rules.get("dedupe", {}).get("export_max_deals", 300))
    web_public = settings.root_dir / "web" / "public" / "data" if export_to_web_public else None
    report.exported_files = store.export_static_json(
        output_dir=settings.data_dir,
        max_deals=export_max,
        also_copy_to=web_public,
    )
    return report


def run_digest(settings: AppSettings, store: RadarStore) -> int:
    digest_cfg = settings.rules.get("digest", {}) or {}
    lookback = int(digest_cfg.get("lookback_hours", 24))
    max_a = int(digest_cfg.get("max_a_items", 12))
    max_b = int(digest_cfg.get("max_b_items", 10))

    pending = store.list_pending_digest_deals(lookback_hours=lookback, grades=("A", "B"))
    a_items = [d for d in pending if d.grade == "A"][:max_a]
    b_items = [d for d in pending if d.grade == "B"][:max_b]
    if not a_items and not b_items:
        return 0

    notifier = FeishuNotifier(
        webhook_url=settings.feishu_webhook_url,
        secret=settings.feishu_webhook_secret,
        dashboard_url=settings.dashboard_url,
        dry_run=settings.dry_run,
    )
    with build_http_client(timeout=15.0, proxy=settings.http_proxy) as client:
        ok = notifier.send_digest(a_items, b_items, client)
    if ok and not settings.dry_run and notifier.configured:
        store.mark_digest_sent([d.id for d in a_items + b_items])
    return len(a_items) + len(b_items)
