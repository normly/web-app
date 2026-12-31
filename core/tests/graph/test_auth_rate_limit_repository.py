# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from datetime import datetime, timedelta, timezone

from normly_core.graph.postgres.repositories import PostgresAuthRateLimitRepository

_WINDOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def test_record_returns_the_running_count_per_key_and_window(db_session):
    repo = PostgresAuthRateLimitRepository(db_session)

    assert [repo.record(key="k", window_start=_WINDOW) for _ in range(3)] == [1, 2, 3]
    assert repo.record(key="other", window_start=_WINDOW) == 1
    assert repo.record(key="k", window_start=_WINDOW + timedelta(hours=1)) == 1


def test_release_takes_one_count_back(db_session):
    repo = PostgresAuthRateLimitRepository(db_session)
    repo.record(key="k", window_start=_WINDOW)
    repo.record(key="k", window_start=_WINDOW)

    repo.release(key="k", window_start=_WINDOW)

    assert repo.record(key="k", window_start=_WINDOW) == 2


def test_delete_buckets_before_removes_only_older_windows(db_session):
    repo = PostgresAuthRateLimitRepository(db_session)
    repo.record(key="old", window_start=_WINDOW - timedelta(hours=3))
    repo.record(key="new", window_start=_WINDOW)

    repo.delete_buckets_before(_WINDOW - timedelta(hours=2))

    assert repo.record(key="old", window_start=_WINDOW - timedelta(hours=3)) == 1
    assert repo.record(key="new", window_start=_WINDOW) == 2
