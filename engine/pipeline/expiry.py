"""Automatic deal expiration detection for archiving stale promos cleanly."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone

_DATE_PATTERNS = [
    re.compile(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})"),
    re.compile(r"(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?"),
]


def parse_deadline_date(deadline: str | None) -> date | None:
    """Extract an explicit calendar date (YYYY-MM-DD) from deadline text.

    Returns None for vague phrases like '抢完为止', '长期有效', '认证通过起最长1年'
    so we never mistakenly archive active deals.
    """
    if not deadline:
        return None
    text = deadline.strip()
    if not text:
        return None

    for pat in _DATE_PATTERNS:
        m = pat.search(text)
        if m:
            try:
                year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
                return date(year, month, day)
            except ValueError:
                continue
    return None


def is_deal_expired(
    deadline: str | None,
    verify_status: str = "unverified",
    today: date | None = None,
) -> bool:
    """Return True if deadline has strictly passed or deal is flagged suspect/expired."""
    ref_today = today or datetime.now(timezone.utc).date()
    parsed = parse_deadline_date(deadline)
    if parsed is not None and parsed < ref_today:
        return True
    if verify_status == "suspect":
        return True
    return False
