# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""
How much one account may store per day (REQ-SEC-010).

Graph answers cost no tokens and so pass the budget guard, but every question
of a signed-in account is stored, and a new chat also stores its
jurisdiction. These limits bound that storage per account and UTC day. The
counts come from the stored rows, so every replica sees the same numbers and
a deleted chat no longer counts. A per-account lock held until the request
commits keeps concurrent requests of one account from passing one count
together; they wait for each other instead.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from normly_chat.budget_guard import BudgetExhausted, next_day_start
from normly_chat.budget_settings import BudgetSettings


class StorageLimitReached(BudgetExhausted):
    """Answered like a spent quota: 429 with the reason and the reset time."""

    def __init__(self, resets_at: datetime):
        super().__init__("storage_limit_reached", resets_at, anonymous=False)


class StoredChatLimits:
    def __init__(
        self, chat_repo, account_id: uuid.UUID, settings: BudgetSettings, now: datetime,
    ):
        self._chat_repo = chat_repo
        self._account_id = account_id
        self._settings = settings
        self._resets_at = next_day_start(now)
        self._day_start = self._resets_at - timedelta(days=1)

    def check_question(self) -> None:
        # Held until the request's transaction commits the new rows, so two
        # requests of one account cannot both pass the same count.
        self._chat_repo.lock_chat_storage(self._account_id)
        asked = self._chat_repo.count_questions_since(self._account_id, self._day_start)
        if asked >= self._settings.account_questions_daily:
            raise StorageLimitReached(self._resets_at)

    def check_new_session(self) -> None:
        created = self._chat_repo.count_sessions_created_since(self._account_id, self._day_start)
        if created >= self._settings.account_sessions_daily:
            raise StorageLimitReached(self._resets_at)
