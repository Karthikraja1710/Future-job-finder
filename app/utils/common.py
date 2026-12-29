"""Pagination, background task tracking, and upload validation utilities."""

from __future__ import annotations

import re
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile

ALLOWED_UPLOAD_EXTENSIONS = {".csv", ".json", ".xlsx", ".xls"}
_SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    return _SAFE_NAME_RE.sub("_", base)[:120]


async def save_validated_upload(upload: UploadFile, target_dir: Path, max_bytes: int) -> Path:
    """Validate extension, size limit, and sanitize filename before persisting an upload."""
    if not upload.filename:
        raise HTTPException(status_code=400, detail="Missing upload filename.")
    suffix = Path(upload.filename).suffix.lower()
    if suffix not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file extension '{suffix}'. Allowed: {sorted(ALLOWED_UPLOAD_EXTENSIONS)}",
        )
    content = await upload.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB).",
        )
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex[:8]}_{sanitize_filename(upload.filename)}"
    dest = target_dir / safe_name
    dest.write_bytes(content)
    return dest


# Thread-safe lightweight background task registry
_TASKS_LOCK = threading.Lock()
_TASKS: dict[str, dict[str, Any]] = {}


def create_task(task_type: str, description: str) -> str:
    task_id = uuid.uuid4().hex
    with _TASKS_LOCK:
        _TASKS[task_id] = {
            "task_id": task_id,
            "task_type": task_type,
            "description": description,
            "status": "pending",
            "result": None,
            "error": None,
            "created_at": datetime.now(UTC).isoformat(),
            "updated_at": datetime.now(UTC).isoformat(),
        }
    return task_id


def update_task(
    task_id: str,
    status: str,
    result: Any = None,
    error: str | None = None,
) -> None:
    with _TASKS_LOCK:
        if task_id in _TASKS:
            _TASKS[task_id]["status"] = status
            _TASKS[task_id]["result"] = result
            _TASKS[task_id]["error"] = error
            _TASKS[task_id]["updated_at"] = datetime.now(UTC).isoformat()


def get_task(task_id: str) -> dict[str, Any] | None:
    with _TASKS_LOCK:
        task = _TASKS.get(task_id)
        return dict(task) if task else None


def list_tasks() -> list[dict[str, Any]]:
    with _TASKS_LOCK:
        return [dict(v) for v in reversed(list(_TASKS.values()))][:30]
