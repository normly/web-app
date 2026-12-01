# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

import uuid
from datetime import datetime, timezone

import pytest

from normly_chat.budget_settings import BudgetSettings
from normly_chat.stored_chat_limits import StorageLimitReached, StoredChatLimits


class _RecordingRepo:
    def __init__(self, sessions=0, questions=0):
        self.calls, self._sessions, self._questions = [], sessions, questions

    def lock_chat_storage(self, account_id):
        self.calls.append("lock")

    def count_questions_since(self, account_id, since):
        self.calls.append("count_questions")
        return self._questions

    def count_sessions_created_since(self, account_id, since):
        self.calls.append("count_sessions")
        return self._sessions


def _limits(repo):
    settings = BudgetSettings.from_env({
        "NORMLY_CHAT_SESSIONS_PER_ACCOUNT_DAILY": "2", "NORMLY_CHAT_QUESTIONS_PER_ACCOUNT_DAILY": "3",
    })
    return StoredChatLimits(repo, uuid.uuid4(), settings, datetime.now(timezone.utc))


def test_the_account_is_locked_before_anything_is_counted():
    repo = _RecordingRepo()
    limits = _limits(repo)

    limits.check_question()
    limits.check_new_session()

    assert repo.calls == ["lock", "count_questions", "count_sessions"]


@pytest.mark.parametrize(("sessions", "questions", "check"), [
    (0, 3, "check_question"), (2, 0, "check_new_session"),
])
def test_a_reached_limit_is_refused(sessions, questions, check):
    with pytest.raises(StorageLimitReached):
        getattr(_limits(_RecordingRepo(sessions, questions)), check)()
