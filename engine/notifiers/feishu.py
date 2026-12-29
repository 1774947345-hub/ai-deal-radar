"""Feishu custom bot webhook notifier with interactive card formatting & HMAC signing."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

import httpx

from engine.models import DealCard
from engine.notifiers.base import BaseNotifier

VERIFY_BADGE = {
    "official_verified": "已核验官网",
    "community_verified": "多源交叉确认",
    "unverified": "待核实",
    "suspect": "疑似失效/风险",
}


def _sign_feishu(secret: str, timestamp: str) -> str:
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(
        string_to_sign.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).digest()
    return base64.b64encode(hmac_code).decode("utf-8")


class FeishuNotifier(BaseNotifier):
    def __init__(
        self,
        webhook_url: str = "",
        secret: str = "",
        dashboard_url: str = "",
        dry_run: bool = False,
    ) -> None:
        self.webhook_url = webhook_url.strip()
        self.secret = secret.strip()
        self.dashboard_url = dashboard_url.strip()
        self.dry_run = dry_run

    @property
    def configured(self) -> bool:
        return bool(self.webhook_url)

    def _post(self, card_payload: dict[str, Any], client: httpx.Client) -> bool:
        body: dict[str, Any] = {"msg_type": "interactive", "card": card_payload}
        if self.secret:
            ts = str(int(time.time()))
            body["timestamp"] = ts
            body["sign"] = _sign_feishu(self.secret, ts)

        if self.dry_run or not self.webhook_url:
            print("[DRY-RUN Feishu Card]")
            print(json.dumps(body, ensure_ascii=False, indent=2)[:1800])
            return False

        try:
            resp = client.post(self.webhook_url, json=body, timeout=12.0)
            resp.raise_for_status()
            data = resp.json()
            return data.get("code", 0) == 0
        except Exception as exc:  # noqa: BLE001
            print(f"[FeishuNotifier Error] {exc}")
            return False

    def send_instant_alert(self, deal: DealCard, client: httpx.Client) -> bool:
        reqs = " · ".join(deal.requirements) if deal.requirements else "以原帖条款为准"
        risk_text = "\n".join(f"- {r}" for r in deal.risks) if deal.risks else "暂无明显避坑提醒"
        steps_text = "\n".join(f"{i}. {s}" for i, s in enumerate(deal.claim_steps, 1))
        elements: list[dict[str, Any]] = [
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": (
                        f"**{deal.summary}**\n\n"
                        f"**品类**：{deal.category_label}　｜　**成本**：{deal.cost_label}\n"
                        f"**评分**：{deal.grade} 级（{deal.score}/100）　｜　**核验**：{VERIFY_BADGE.get(deal.verify_status, '待核实')}（{deal.source_count}源）\n"
                        f"**门槛**：{reqs}\n"
                        f"**截止**：{deal.deadline or '未注明 / 抢完即止'}"
                    ),
                },
            }
        ]
        if steps_text:
            elements.append(
                {
                    "tag": "div",
                    "text": {"tag": "lark_md", "content": f"**领取要点**\n{steps_text}"},
                }
            )
        elements.append(
            {
                "tag": "div",
                "text": {"tag": "lark_md", "content": f"**避坑提醒**\n{risk_text}"},
            }
        )

        actions: list[dict[str, Any]] = [
            {
                "tag": "button",
                "text": {"tag": "plain_text", "content": "直达活动 / 原帖"},
                "type": "primary",
                "url": deal.official_url or deal.primary_url,
            }
        ]
        if self.dashboard_url:
            actions.append(
                {
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": "打开羊毛看板"},
                    "type": "default",
                    "url": self.dashboard_url,
                }
            )
        elements.append({"tag": "action", "actions": actions})

        card = {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "red",
                "title": {"tag": "plain_text", "content": f"🔥 [S级神价/大羊毛] {deal.title}"},
            },
            "elements": elements,
        }
        return self._post(card, client)

    def send_digest(
        self, a_items: list[DealCard], b_items: list[DealCard], client: httpx.Client
    ) -> bool:
        lines: list[str] = []
        if a_items:
            lines.append("**✨ A 级精选（建议优先关注）**")
            for i, d in enumerate(a_items, 1):
                url = d.official_url or d.primary_url
                lines.append(
                    f"{i}. **[{d.title}]({url})**\n"
                    f"　 `{d.category_label}` · `{d.cost_label}` · {d.score}分 · {VERIFY_BADGE.get(d.verify_status, '')}"
                )
        if b_items:
            if lines:
                lines.append("")
            lines.append("**📌 B 级参考**")
            for d in b_items:
                url = d.official_url or d.primary_url
                lines.append(f"- [{d.title}]({url})（{d.cost_label} · {d.score}分）")

        elements: list[dict[str, Any]] = [
            {"tag": "div", "text": {"tag": "lark_md", "content": "\n".join(lines)}}
        ]
        if self.dashboard_url:
            elements.append(
                {
                    "tag": "action",
                    "actions": [
                        {
                            "tag": "button",
                            "text": {"tag": "plain_text", "content": "查看完整看板与价格走势"},
                            "type": "primary",
                            "url": self.dashboard_url,
                        }
                    ],
                }
            )
        card = {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "blue",
                "title": {
                    "tag": "plain_text",
                    "content": f"📡 AI 羊毛日报（A级 {len(a_items)} 条 · B级 {len(b_items)} 条）",
                },
            },
            "elements": elements,
        }
        return self._post(card, client)
