"""Unit tests for the optional built-in World Bank ingestion scheduler."""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import httpx
import pytest

from app.services import scheduler


@pytest.mark.unit
def test_scheduler_disabled_by_default(monkeypatch):
    monkeypatch.setenv("ENABLE_SCHEDULER", "false")
    from app.config.settings import get_settings

    get_settings.cache_clear()
    try:
        async def _run():
            started = scheduler.start_scheduler()
            assert started is False
            assert scheduler.get_scheduler_status()["enabled"] is False
            await scheduler.stop_scheduler()

        asyncio.run(_run())
    finally:
        get_settings.cache_clear()


@pytest.mark.unit
def test_scheduler_starts_once_and_stops_cleanly(monkeypatch):
    monkeypatch.setenv("ENABLE_SCHEDULER", "true")
    monkeypatch.setenv("SCHEDULER_INTERVAL_HOURS", "24")
    from app.config.settings import get_settings

    get_settings.cache_clear()
    try:
        async def _run():
            with patch.object(scheduler, "_seconds_until_next_run", return_value=86400.0):
                first = scheduler.start_scheduler()
                second = scheduler.start_scheduler()
                assert first is True
                assert second is False  # duplicate execution prevented
                status = scheduler.get_scheduler_status()
                assert status["running"] is True
                assert status["interval_hours"] == 24
                await scheduler.stop_scheduler()
                assert scheduler.get_scheduler_status()["running"] is False

        asyncio.run(_run())
    finally:
        get_settings.cache_clear()


@pytest.mark.unit
def test_scheduler_handles_timeout_and_prevents_overlap():
    # Timeout handled safely without crashing
    with patch.object(
        scheduler.WorldBankAPILoader,
        "load",
        side_effect=httpx.TimeoutException("simulated timeout"),
    ):
        outcome = scheduler._release_lock_wrapper(trigger_type="test")
        assert outcome["status"] == "failed"
        assert "timed out" in outcome["error"].lower()

    # Overlap guard skips execution when lock is already held
    assert scheduler._SYNC_LOCK.acquire(blocking=False) is True
    try:
        overlap = scheduler.run_scheduled_world_bank_sync(trigger_type="test")
        assert overlap["status"] == "skipped_overlap"
    finally:
        scheduler._SYNC_LOCK.release()
