"""Collector registry building all enabled v1 collectors from sources.yaml."""

from __future__ import annotations

from typing import Any

from engine.collectors.base import BaseCollector
from engine.collectors.github_feeds import GitHubFeedCollector
from engine.collectors.price_sites import PriceSiteCollector
from engine.collectors.rss import RSSCollector
from engine.collectors.youtube import YouTubeCollector


def build_collectors(sources_cfg: dict[str, Any], proxy: str = "") -> list[BaseCollector]:
    collectors: list[BaseCollector] = []

    for cfg in sources_cfg.get("github_feeds", []) or []:
        if cfg.get("enabled"):
            collectors.append(GitHubFeedCollector(cfg, proxy=proxy))

    for cfg in sources_cfg.get("price_sites", []) or []:
        if cfg.get("enabled"):
            collectors.append(PriceSiteCollector(cfg, proxy=proxy))

    for cfg in sources_cfg.get("rss_feeds", []) or []:
        if cfg.get("enabled"):
            collectors.append(RSSCollector(cfg, proxy=proxy))

    for cfg in sources_cfg.get("youtube_channels", []) or []:
        if cfg.get("enabled"):
            collectors.append(YouTubeCollector(cfg, proxy=proxy))

    # v2 extension point: social_plugins (telegram_channels / x_accounts / bilibili_users / xiaohongshu_keywords)
    return collectors
