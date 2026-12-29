"""Base notifier interface for pluggable alert channels."""

from __future__ import annotations

from abc import ABC, abstractmethod

import httpx

from engine.models import DealCard


class BaseNotifier(ABC):
    @abstractmethod
    def send_instant_alert(self, deal: DealCard, client: httpx.Client) -> bool:
        raise NotImplementedError

    @abstractmethod
    def send_digest(
        self, a_items: list[DealCard], b_items: list[DealCard], client: httpx.Client
    ) -> bool:
        raise NotImplementedError
