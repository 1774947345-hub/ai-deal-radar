"""Core Pydantic data models shared across collectors, pipeline, storage, and notifiers."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

CategoryKey = Literal[
    "activity_student",
    "signup_daily",
    "paid_deal",
    "api_compute",
    "software_promo",
]

GradeKey = Literal["S", "A", "B", "C"]
VerifyStatus = Literal["official_verified", "community_verified", "unverified", "suspect"]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class SourceRef(BaseModel):
    """Evidence link from a single upstream source."""

    source_id: str
    source_name: str
    source_type: str
    url: str
    title: str = ""
    published_at: str | None = None
    trust_level: str = "medium"


class RawItem(BaseModel):
    """Unprocessed item emitted by any collector."""

    external_id: str
    source_id: str
    source_name: str
    source_type: Literal["github_feed", "price_site", "rss", "youtube", "vendor_watch", "social_plugin"]
    title: str
    url: str
    summary: str = ""
    content: str = ""
    published_at: str | None = None
    fetched_at: str = Field(default_factory=utc_now_iso)
    trust_level: str = "medium"
    region: str = "global"
    category_hint: CategoryKey | None = None
    tags: list[str] = Field(default_factory=list)
    deadline_hint: str | None = None
    price_hint: float | None = None
    currency_hint: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class DealCard(BaseModel):
    """Normalized, deduplicated, verified deal card exported to JSON & Feishu."""

    id: str
    title: str
    summary: str
    brand: str = ""
    category: CategoryKey
    category_label: str
    grade: GradeKey
    score: int = Field(ge=0, le=100)
    region: str = "global"  # cn | global | cn_global
    cost_label: str = "未知"
    is_free: bool = False
    benefit: str = ""
    requirements: list[str] = Field(default_factory=list)
    needs_card: bool | None = None
    needs_edu: bool | None = None
    needs_kyc: bool | None = None
    needs_vpn: bool | None = None
    deadline: str | None = None
    claim_steps: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    official_url: str | None = None
    primary_url: str
    verify_status: VerifyStatus = "unverified"
    verify_notes: str = ""
    price_cny: float | None = None
    baseline_cny: float | None = None
    discount_pct: float | None = None
    sources: list[SourceRef] = Field(default_factory=list)
    source_count: int = 1
    first_seen_at: str = Field(default_factory=utc_now_iso)
    last_seen_at: str = Field(default_factory=utc_now_iso)
    notified_at: str | None = None
    is_spam: bool = False
    is_expired: bool = False
    llm_processed: bool = False


class PriceSnapshot(BaseModel):
    """Time-series price observation for low-price monitoring."""

    id: str
    source_id: str
    product_key: str
    app_slug: str
    plan_slug: str
    region_code: str
    region_label: str
    currency_code: str
    local_price: float
    cny_price: float
    us_cny_price: float | None = None
    discount_pct: float | None = None
    source_url: str = ""
    captured_at: str = Field(default_factory=utc_now_iso)


class SourceStatus(BaseModel):
    """Health report for a single collector run."""

    source_id: str
    source_name: str
    source_type: str
    ok: bool
    items_count: int = 0
    duration_ms: int = 0
    error: str | None = None
    checked_at: str = Field(default_factory=utc_now_iso)
