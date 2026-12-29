"""CLI entry point for AI Deal Radar.

Usage:
  python -m engine.cli run      # Collect, process, verify, alert S-grade, export JSON
  python -m engine.cli collect  # Collect & export without sending alerts
  python -m engine.cli digest   # Send daily Feishu digest for pending A/B deals
  python -m engine.cli export   # Re-export static JSON from SQLite
"""

from __future__ import annotations

import argparse
import sys

from engine.config import load_settings
from engine.pipeline import run_collection, run_digest
from engine.storage import RadarStore


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ai-deal-radar")
    parser.add_argument(
        "command",
        choices=["run", "collect", "digest", "export"],
        help="Action to execute",
    )
    parser.add_argument("--dry-run", action="store_true", help="Do not send live notifications")
    args = parser.parse_args(argv)

    settings = load_settings()
    if args.dry_run:
        settings.dry_run = True

    store = RadarStore(settings.db_path)
    try:
        if args.command in {"run", "collect"}:
            report = run_collection(
                settings=settings,
                store=store,
                send_instant_alerts=(args.command == "run"),
                export_to_web_public=True,
            )
            ok_cnt = sum(1 for s in report.statuses if s.ok)
            print(
                f"[AI Deal Radar] Sources: {ok_cnt}/{len(report.statuses)} OK | "
                f"Raw: {report.raw_count} | Filtered: {report.prefiltered_count} | "
                f"Clusters: {report.clusters_count} | Saved: {report.saved_count} | "
                f"Snapshots: {report.price_snapshots_count} | New S-Alerts: {len(report.new_s_alerts)}"
            )
            for st in report.statuses:
                flag = "OK" if st.ok else "FAIL"
                extra = f" ({st.error})" if st.error else ""
                print(f"  - [{flag}] {st.source_id}: {st.items_count} items in {st.duration_ms}ms{extra}")
            return 0

        if args.command == "digest":
            sent = run_digest(settings, store)
            print(f"[AI Deal Radar] Digest processed {sent} A/B items.")
            return 0

        if args.command == "export":
            export_max = int(settings.rules.get("dedupe", {}).get("export_max_deals", 300))
            files = store.export_static_json(
                output_dir=settings.data_dir,
                max_deals=export_max,
                also_copy_to=settings.root_dir / "web" / "public" / "data",
            )
            print(f"[AI Deal Radar] Exported: {', '.join(str(p) for p in files.values())}")
            return 0
    finally:
        store.close()

    return 1


if __name__ == "__main__":
    sys.exit(main())
