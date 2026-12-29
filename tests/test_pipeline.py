"""Unit tests for AI Deal Radar core pipeline and storage."""

from pathlib import Path

from engine.collectors.github_feeds import GitHubFeedCollector
from engine.models import DealCard, RawItem
from engine.pipeline.dedupe import cluster_items
from engine.pipeline.llm_extract import build_rule_card
from engine.pipeline.prefilter import normalize_url, rule_prefilter, score_to_grade
from engine.storage import RadarStore

SAMPLE_RULES = {
    "include_keywords": ["ai", "gemini", "学生", "免费", "token", "aliyun", "阿里云", "workbuddy"],
    "exclude_keywords": ["网易云音乐", "话费券"],
    "risk_keywords": ["绑卡", "需审核", "数据共享"],
    "categories": {
        "activity_student": {"label": "限时活动 / 学生与区域福利", "keywords": ["学生", "阿里云", "edu"]},
        "signup_daily": {"label": "注册送 / 每日签到 / 限免模型", "keywords": ["每日", "积分", "workbuddy"]},
        "paid_deal": {"label": "低价付费订阅 / 卡网好价", "keywords": ["低价", "plus", "pro"]},
        "api_compute": {"label": "免费 / 高性价比 API 与算力", "keywords": ["token", "api"]},
        "software_promo": {"label": "AI 软件 / 工具限免促销", "keywords": ["软件", "工具"]},
    },
    "scoring": {"s_threshold": 82, "a_threshold": 65, "b_threshold": 45},
    "price_alerts": {"region_discount_s_pct": 45, "region_discount_a_pct": 25},
}


def test_normalize_url_strips_tracking():
    url = "https://example.com/deal/?utm_source=x&utm_medium=y&id=123"
    assert normalize_url(url) == "https://example.com/deal?id=123"


def test_prefilter_drops_excluded_and_unrelated():
    items = [
        RawItem(
            external_id="1",
            source_id="s1",
            source_name="V2EX",
            source_type="rss",
            title="网易云音乐免费领7天会员",
            url="https://v2ex.com/t/1",
        ),
        RawItem(
            external_id="2",
            source_id="s1",
            source_name="V2EX",
            source_type="rss",
            title="今天天气真好",
            url="https://v2ex.com/t/2",
        ),
        RawItem(
            external_id="3",
            source_id="s1",
            source_name="V2EX",
            source_type="rss",
            title="WorkBuddy 新用户送积分且每日免费模型",
            url="https://v2ex.com/t/3",
        ),
    ]
    kept = rule_prefilter(items, SAMPLE_RULES)
    assert len(kept) == 1
    assert kept[0].external_id == "3"


def test_dedupe_clusters_similar_titles_and_preserves_sources():
    items = [
        RawItem(
            external_id="a",
            source_id="gh",
            source_name="Daily Manuals",
            source_type="github_feed",
            title="亚马逊 Kiro 学生计划月领 1000 积分",
            url="https://kiro.dev/students",
            trust_level="verified",
        ),
        RawItem(
            external_id="b",
            source_id="rss",
            source_name="V2EX",
            source_type="rss",
            title="亚马逊 Kiro 学生计划 月领 1000 积分!",
            url="https://www.v2ex.com/t/999",
            trust_level="medium",
        ),
    ]
    clusters = cluster_items(items, title_threshold=0.72)
    assert len(clusters) == 1
    assert len(clusters[0]) == 2
    card = build_rule_card(clusters[0], SAMPLE_RULES)
    assert card.source_count == 2
    assert card.grade in {"S", "A"}


def test_narusaka_parser_extracts_origin_url():
    collector = GitHubFeedCollector({"id": "n", "name": "N", "url": "https://example.com"})
    sample = [
        {
            "id": "amd-free",
            "title": "AMD Token Factory 每日免费API额度",
            "cat": "领 Token",
            "desc": "每日5 pts免费调DeepSeek/GLM",
            "url": "https://developer.amd.com.cn/radeon/tokenfactory",
            "deadline": "2027-01-03",
            "note": "免绑卡",
            "date": "2026-12-29",
            "tags": ["免绑卡"],
            "detail": "内容... 来源：https://linux.do/t/topic/3446879",
        }
    ]
    items = collector._parse_narusaka(sample, 10, "high", "cn_global")
    assert len(items) == 1
    assert items[0].extra["community_origin_url"] == "https://linux.do/t/topic/3446879"
    assert items[0].category_hint == "api_compute"


def test_store_upsert_and_export(tmp_path: Path):
    db_path = tmp_path / "state.db"
    store = RadarStore(db_path)
    try:
        card = DealCard(
            id="deal-1",
            title="阿里云学生 300 元大模型券",
            summary="高校认证可领 300 元无门槛代金券",
            category="activity_student",
            category_label="限时活动 / 学生与区域福利",
            grade="S",
            score=90,
            is_free=True,
            cost_label="免费",
            primary_url="https://university.aliyun.com",
            verify_status="official_verified",
        )
        saved, is_new = store.upsert_deal(card)
        assert is_new is True
        assert saved.grade == "S"

        exported = store.export_static_json(tmp_path / "out")
        assert (tmp_path / "out" / "deals.json").exists()
        assert (tmp_path / "out" / "meta.json").exists()
        assert "deals.json" in exported
    finally:
        store.close()


def test_score_to_grade():
    assert score_to_grade(90, SAMPLE_RULES) == "S"
    assert score_to_grade(70, SAMPLE_RULES) == "A"
    assert score_to_grade(50, SAMPLE_RULES) == "B"
    assert score_to_grade(30, SAMPLE_RULES) == "C"


def test_youtube_handle_html_channel_id_extraction():
    from engine.collectors.youtube import _extract_channel_id_from_html

    html_rss = '<link rel="alternate" type="application/rss+xml" href="https://www.youtube.com/feeds/videos.xml?channel_id=UCvijahEyGtvMpmMHBu4FS2w">'
    assert _extract_channel_id_from_html(html_rss) == "UCvijahEyGtvMpmMHBu4FS2w"

    html_ext = '{"externalId":"UCawZsQWqfGSbCI5yjkdVkTA","title":"Matthew Berman"}'
    assert _extract_channel_id_from_html(html_ext) == "UCawZsQWqfGSbCI5yjkdVkTA"


def test_vendor_watch_diff_detection():
    from engine.collectors.vendor_watch import _compute_hash, compute_added_diff

    old = "阿里云高校计划\n完成学生认证可领取基础福利"
    new = "阿里云高校计划\n完成学生认证可领取基础福利\n新增：百炼大模型300元无门槛代金券限时发放"
    assert _compute_hash(old) != _compute_hash(new)
    added = compute_added_diff(old, new)
    assert "300元无门槛代金券" in added


def test_expiry_detection():
    from datetime import date

    from engine.pipeline.expiry import is_deal_expired, parse_deadline_date

    today = date(2026, 12, 29)
    assert parse_deadline_date("2026-12-25") == date(2026, 12, 25)
    assert parse_deadline_date("2027年1月3日") == date(2027, 1, 3)
    assert parse_deadline_date("长期有效 / 抢完为止") is None
    assert is_deal_expired("2026-12-25", today=today) is True
    assert is_deal_expired("2027-01-03", today=today) is False
    assert is_deal_expired("未注明", verify_status="suspect", today=today) is True


def test_telegram_public_html_parser():
    from engine.collectors.telegram import _parse_telegram_html

    sample_html = """
    <div class="tgme_widget_message_wrap">
      <div class="tgme_widget_message" data-post="demo/42">
        <div class="tgme_widget_message_text">
          阿里云高校计划新活动上线，学生认证免费领 300 元大模型代金券！
          <a href="https://university.aliyun.com/">直达链接</a>
        </div>
        <a class="tgme_widget_message_date" href="https://t.me/demo/42">
          <time datetime="2026-12-29T08:00:00+00:00"></time>
        </a>
      </div>
    </div>
    """
    items = _parse_telegram_html(sample_html, "demo", "tg_demo", "TG Demo")
    assert len(items) == 1
    assert items[0].url == "https://university.aliyun.com/"
    assert "300 元" in items[0].summary


def test_price_site_same_source_never_merges_by_title():
    from engine.pipeline.dedupe import distinct_source_count

    items = [
        RawItem(
            external_id="p1",
            source_id="lowb_market_api",
            source_name="lowb.cc",
            source_type="price_site",
            title="[卡网低价] OpenAI ChatGPT Plus 月付 最低 ¥110",
            url="https://lowb.cc/products/1",
        ),
        RawItem(
            external_id="p2",
            source_id="lowb_market_api",
            source_name="lowb.cc",
            source_type="price_site",
            title="[卡网低价] OpenAI ChatGPT Plus 独享 最低 ¥125",
            url="https://lowb.cc/products/2",
        ),
    ]
    clusters = cluster_items(items, title_threshold=0.72)
    assert len(clusters) == 2
    assert distinct_source_count(items) == 1


def test_card_shop_score_capped_and_official_url_none():
    from engine.pipeline.prefilter import compute_baseline_score

    item = RawItem(
        external_id="c1",
        source_id="lowb_market_api",
        source_name="lowb.cc",
        source_type="price_site",
        title="[卡网低价] ChatGPT Plus 史低 ¥60",
        url="https://lowb.cc/products/99",
        summary="省 60% 限时",
        trust_level="verified",
        extra={
            "discount_pct": 60,
            "is_third_party_shop": True,
            "channel": "card_shop",
            "official_url": None,
            "default_risks": ["第三方卡网存在掉车/封号/跑路风险"],
        },
    )
    score = compute_baseline_score(item, 3, SAMPLE_RULES)
    assert score <= 72
    card = build_rule_card([item], SAMPLE_RULES)
    assert card.official_url is None
    assert card.score <= 72
    assert any("第三方卡网" in r for r in card.risks)


def test_vendor_watch_first_run_is_silent(tmp_path: Path):
    from unittest.mock import MagicMock

    from engine.collectors.vendor_watch import VendorWatchCollector

    store = RadarStore(tmp_path / "vw.db")
    try:
        collector = VendorWatchCollector(
            {
                "id": "vw_test",
                "name": "测试官方活动页",
                "url": "https://example.com/promo",
                "brand": "TestAI",
                "use_jina_fallback": False,
            },
            store=store,
        )
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.text = "<html><body>" + ("阿里云高校计划学生认证领取300元代金券活动说明 " * 5) + "</body></html>"
        fake_client = MagicMock()
        fake_client.get.return_value = fake_resp

        items, snaps = collector.collect(fake_client)
        assert items == []
        assert snaps == []
        assert store.get_page_watch("vw_test") is not None
    finally:
        store.close()


def test_hn_algolia_parser():
    from unittest.mock import MagicMock

    from engine.collectors.rss import RSSCollector

    collector = RSSCollector(
        {
            "id": "hn",
            "name": "HN",
            "parser": "hn_algolia",
            "url": "https://hn.algolia.com/api/v1/search_by_date",
        }
    )
    fake_resp = MagicMock()
    fake_resp.raise_for_status.return_value = None
    fake_resp.json.return_value = {
        "hits": [
            {
                "objectID": "12345",
                "title": "Free AI credits for students",
                "url": "https://example.com/hn",
                "points": 88,
                "num_comments": 12,
                "created_at": "2026-12-29T10:00:00Z",
            }
        ]
    }
    fake_client = MagicMock()
    fake_client.get.return_value = fake_resp
    items = collector._collect_hn_algolia(fake_client, "https://hn.algolia.com/api/v1/search_by_date")
    assert len(items) == 1
    assert items[0].url == "https://example.com/hn"
    assert "88 points" in items[0].summary


def test_store_splits_official_and_card_shop_prices(tmp_path: Path):
    from engine.models import PriceSnapshot

    store = RadarStore(tmp_path / "split.db")
    try:
        store.record_price_snapshots(
            [
                PriceSnapshot(
                    id="s1",
                    source_id="priceai_official_regions",
                    product_key="gemini:pro:IN",
                    app_slug="gemini",
                    plan_slug="pro",
                    region_code="IN",
                    region_label="印度",
                    currency_code="INR",
                    local_price=1950,
                    cny_price=140.0,
                    us_cny_price=145.0,
                    discount_pct=3.4,
                    source_url="https://apps.apple.com/in/app/gemini",
                ),
                PriceSnapshot(
                    id="s2",
                    source_id="lowb_market_api",
                    product_key="lowb:chatgpt_plus:CN",
                    app_slug="openai",
                    plan_slug="chatgpt_plus",
                    region_code="CN",
                    region_label="OpenAI ChatGPT Plus",
                    currency_code="CNY",
                    local_price=118.0,
                    cny_price=118.0,
                    us_cny_price=125.0,
                    discount_pct=5.6,
                    source_url="https://lowb.cc/products/1",
                ),
                PriceSnapshot(
                    id="s3",
                    source_id="lowb_market_api",
                    product_key="lowb:junk:CN",
                    app_slug="openai",
                    plan_slug="junk",
                    region_code="CN",
                    region_label="套餐未标明",
                    currency_code="CNY",
                    local_price=0.01,
                    cny_price=0.01,
                    us_cny_price=30.0,
                    discount_pct=99.9,
                    source_url="https://lowb.cc/products/2",
                ),
            ]
        )
        store.purge_legacy_noise()
        split = store.get_price_history_split()
        assert len(split["official_regions"]) == 1
        assert len(split["card_shops"]) == 1
        assert split["official_regions"][0]["channel"] == "official_region"
        assert split["card_shops"][0]["channel"] == "card_shop"
    finally:
        store.close()
