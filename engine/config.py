"""YAML and environment configuration loader."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class AppSettings:
    root_dir: Path = ROOT_DIR
    config_dir: Path = field(default_factory=lambda: ROOT_DIR / "config")
    data_dir: Path = field(default_factory=lambda: ROOT_DIR / "data")
    db_path: Path = field(default_factory=lambda: ROOT_DIR / "data" / "state.db")

    # LLM (OpenAI-compatible)
    llm_enabled: bool = True
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    llm_max_items_per_run: int = 40

    # Feishu notifier
    feishu_webhook_url: str = ""
    feishu_webhook_secret: str = ""

    # Verification search
    search_provider: str = "none"
    tavily_api_key: str = ""
    brave_api_key: str = ""

    # Runtime options
    dashboard_url: str = ""
    dry_run: bool = False
    rsshub_base_url: str = "https://rsshub.app"
    http_proxy: str = ""

    # Loaded YAML configs
    sources: dict[str, Any] = field(default_factory=dict)
    rules: dict[str, Any] = field(default_factory=dict)

    @property
    def llm_ready(self) -> bool:
        return bool(self.llm_enabled and self.llm_base_url and self.llm_api_key and self.llm_model)

    @property
    def feishu_ready(self) -> bool:
        return bool(self.feishu_webhook_url)


def load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, dict) else {}


def load_settings(
    sources_path: Path | None = None,
    rules_path: Path | None = None,
    data_dir: Path | None = None,
) -> AppSettings:
    load_dotenv(ROOT_DIR / ".env", override=False)
    load_dotenv(ROOT_DIR / "config" / ".env", override=False)

    resolved_data_dir = data_dir or (ROOT_DIR / "data")
    resolved_data_dir.mkdir(parents=True, exist_ok=True)

    return AppSettings(
        data_dir=resolved_data_dir,
        db_path=resolved_data_dir / "state.db",
        llm_enabled=_parse_bool(os.getenv("LLM_ENABLED"), True),
        llm_base_url=os.getenv("LLM_BASE_URL", "").strip().rstrip("/"),
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
        llm_model=os.getenv("LLM_MODEL", "deepseek-chat").strip(),
        llm_max_items_per_run=int(os.getenv("LLM_MAX_ITEMS_PER_RUN", "40") or "40"),
        feishu_webhook_url=os.getenv("FEISHU_WEBHOOK_URL", "").strip(),
        feishu_webhook_secret=os.getenv("FEISHU_WEBHOOK_SECRET", "").strip(),
        search_provider=os.getenv("SEARCH_PROVIDER", "none").strip().lower(),
        tavily_api_key=os.getenv("TAVILY_API_KEY", "").strip(),
        brave_api_key=os.getenv("BRAVE_API_KEY", "").strip(),
        dashboard_url=os.getenv("DASHBOARD_URL", "").strip(),
        dry_run=_parse_bool(os.getenv("DRY_RUN"), False),
        rsshub_base_url=os.getenv("RSSHUB_BASE_URL", "https://rsshub.app").strip().rstrip("/"),
        http_proxy=os.getenv("HTTP_PROXY", "").strip(),
        sources=load_yaml(sources_path or (ROOT_DIR / "config" / "sources.yaml")),
        rules=load_yaml(rules_path or (ROOT_DIR / "config" / "rules.yaml")),
    )
