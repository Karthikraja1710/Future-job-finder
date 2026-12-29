"""Lightweight stdlib asyncio scheduler for periodic World Bank API v2 ingestion.

Designed for single-worker local development when ENABLE_SCHEDULER=true.
For multi-worker production deployments, keep ENABLE_SCHEDULER=false on API workers
and run this module directly from Cron, Kubernetes CronJob, or a dedicated Docker service:

    python -m app.services.scheduler
"""

from __future__ import annotations

import asyncio
import logging
import sys
import threading
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import desc, select
from sqlalchemy.exc import SQLAlchemyError

from app.config.settings import get_settings
from app.database.models import AuditLog, IngestionRun
from app.database.session import session_scope
from data_pipeline.ingestion.api_loader import WorldBankAPILoader
from data_pipeline.pipeline import ingest_observation_bundle

logger = logging.getLogger(__name__)

_SYNC_LOCK = threading.Lock()
_LIFECYCLE_LOCK = threading.Lock()
_SCHEDULER_TASK: asyncio.Task[None] | None = None

_STATE: dict[str, Any] = {
    "enabled": False,
    "running": False,
    "sync_in_progress": False,
    "interval_hours": 24,
    "last_run_at": None,
    "last_status": None,
    "last_error": None,
    "next_run_at": None,
}


def get_scheduler_status() -> dict[str, Any]:
    """Return a non-sensitive snapshot of scheduler status for health/system APIs."""
    settings = get_settings()
    return {
        **_STATE,
        "enabled": settings.enable_scheduler,
        "interval_hours": settings.scheduler_interval_hours,
        "running": _SCHEDULER_TASK is not None and not _SCHEDULER_TASK.done(),
    }


def _seconds_until_next_run(interval_hours: float) -> float:
    """Compute delay before the next sync using the latest completed World Bank run."""
    interval_seconds = max(3600.0, float(interval_hours) * 3600.0)
    try:
        with session_scope() as db:
            last = db.scalar(
                select(IngestionRun)
                .where(
                    IngestionRun.source_code == "world_bank_v2",
                    IngestionRun.status == "completed",
                )
                .order_by(desc(IngestionRun.started_at))
            )
            if last and last.started_at:
                last_dt = last.started_at
                if last_dt.tzinfo is None:
                    last_dt = last_dt.replace(tzinfo=UTC)
                elapsed = (datetime.now(UTC) - last_dt).total_seconds()
                if 0 <= elapsed < interval_seconds:
                    return max(60.0, interval_seconds - elapsed)
    except Exception as exc:
        logger.warning("Scheduler could not read last ingestion timestamp: %s", exc)
        return min(300.0, interval_seconds)
    # Give FastAPI startup a brief breathing window before the first background fetch
    return 15.0


def _record_audit_log(action: str, resource_id: str | None, status: str, details: dict[str, Any]) -> None:
    try:
        with session_scope() as db:
            db.add(
                AuditLog(
                    user_id=None,
                    action=action,
                    resource_type="scheduler",
                    resource_id=resource_id,
                    status=status,
                    details=details,
                )
            )
    except Exception as exc:
        logger.warning("Scheduler failed to write audit log: %s", exc)


def run_scheduled_world_bank_sync(trigger_type: str = "scheduler") -> dict[str, Any]:
    """Execute one idempotent World Bank sync safely with overlap prevention.

    Reusable as both the background scheduler job and a standalone Cron/Docker command.
    """
    if not _SYNC_LOCK.acquire(blocking=False):
        logger.info("Scheduled sync skipped because another sync is already in progress.")
        return {"status": "skipped_overlap"}

    settings = get_settings()
    _STATE["sync_in_progress"] = True
    _STATE["last_run_at"] = datetime.now(UTC).isoformat()

    try:
        current_year = datetime.now(UTC).year
        loader = WorldBankAPILoader(
            start_year=2000,
            end_year=current_year,
            timeout_seconds=20.0,
            data_dir=settings.data_dir,
        )
        bundle = loader.load()
        with session_scope() as db:
            run = ingest_observation_bundle(
                db,
                bundle,
                trigger_type=trigger_type,
                processed_dir=settings.data_dir / "processed",
            )
            result = {
                "status": "completed",
                "ingestion_run_id": run.id,
                "records_read": run.records_read,
                "records_inserted": run.records_inserted,
                "records_updated": run.records_updated,
                "records_skipped": run.records_skipped,
            }
        _STATE["last_status"] = "completed"
        _STATE["last_error"] = None
        _record_audit_log("scheduled_ingestion", str(result["ingestion_run_id"]), "success", result)
        logger.info(
            "Scheduled World Bank sync completed: run=%s read=%s inserted=%s updated=%s skipped=%s",
            result["ingestion_run_id"],
            result["records_read"],
            result["records_inserted"],
            result["records_updated"],
            result["records_skipped"],
        )
        return result

    except httpx.TimeoutException as exc:
        err = f"World Bank API timed out: {exc}"
    except httpx.HTTPStatusError as exc:
        err = f"World Bank API returned HTTP {exc.response.status_code}: {exc}"
    except httpx.RequestError as exc:
        err = f"Network error while contacting World Bank API: {exc}"
    except SQLAlchemyError as exc:
        err = f"Database error during scheduled sync: {exc}"
    except Exception as exc:
        err = f"Unexpected scheduler error: {exc}"
    else:
        return result  # type: ignore[possibly-undefined]
    finally:
        if "err" in locals():
            _STATE["last_status"] = "failed"
            _STATE["last_error"] = err
            _record_audit_log("scheduled_ingestion", None, "failed", {"error": err})
            logger.warning("Scheduled World Bank sync failed safely (app unaffected): %s", err)
        _STATE["sync_in_progress"] = False
        if _SYNC_LOCK.locked():
            _SYNC_LOCK.release()

    return {"status": "failed", "error": err}


def _release_lock_wrapper(trigger_type: str = "scheduler") -> dict[str, Any]:
    return run_scheduled_world_bank_sync(trigger_type=trigger_type)


async def _scheduler_loop(interval_hours: int) -> None:
    """Asyncio loop sleeping between periodic syncs without blocking HTTP requests."""
    interval_seconds = float(interval_hours) * 3600.0
    delay = await asyncio.to_thread(_seconds_until_next_run, interval_hours)

    while True:
        next_at = datetime.now(UTC) + timedelta(seconds=delay)
        _STATE["next_run_at"] = next_at.isoformat()
        logger.info(
            "Scheduler armed: next World Bank sync in %.0f seconds (%s UTC).",
            delay,
            next_at.strftime("%Y-%m-%d %H:%M:%S"),
        )
        try:
            await asyncio.sleep(delay)
        except asyncio.CancelledError:
            _STATE["next_run_at"] = None
            logger.info("Scheduler loop cancelled cleanly.")
            raise

        # Execute blocking HTTP + SQLAlchemy sync in a worker thread
        await asyncio.to_thread(_release_lock_wrapper, "scheduler")
        delay = interval_seconds


def start_scheduler() -> bool:
    """Start the singleton asyncio scheduler task if enabled. Returns True if newly started."""
    global _SCHEDULER_TASK
    settings = get_settings()
    _STATE["enabled"] = settings.enable_scheduler
    _STATE["interval_hours"] = settings.scheduler_interval_hours

    if not settings.enable_scheduler:
        logger.info("Background ingestion scheduler is disabled (ENABLE_SCHEDULER=false).")
        return False

    with _LIFECYCLE_LOCK:
        if _SCHEDULER_TASK is not None and not _SCHEDULER_TASK.done():
            logger.info("Background ingestion scheduler already running; skipping duplicate start.")
            return False
        loop = asyncio.get_running_loop()
        _SCHEDULER_TASK = loop.create_task(
            _scheduler_loop(settings.scheduler_interval_hours),
            name="world-bank-ingestion-scheduler",
        )
        _STATE["running"] = True
        logger.info(
            "Started background ingestion scheduler (interval=%sh, single-worker mode).",
            settings.scheduler_interval_hours,
        )
        return True


async def stop_scheduler() -> None:
    """Gracefully stop the background scheduler task on application shutdown."""
    global _SCHEDULER_TASK
    with _LIFECYCLE_LOCK:
        task = _SCHEDULER_TASK
        _SCHEDULER_TASK = None
    if task is not None and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    _STATE["running"] = False
    _STATE["next_run_at"] = None


if __name__ == "__main__":
    outcome = _release_lock_wrapper(trigger_type="cron_cli")
    sys.exit(0 if outcome.get("status") in ("completed", "skipped_overlap") else 1)
