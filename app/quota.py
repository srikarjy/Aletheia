"""Daily run limits, per user and for the whole service, so one login cannot drain API credit.

Counts live in Postgres so they survive restarts. If the database is unreachable the counts
fall back to this process's memory: still capped, but reset by a restart.
Cached answers cost nothing and are not counted. Admin batch routes are not limited.
"""

import logging
import os
import threading
from datetime import datetime, timezone

from fastapi import HTTPException

from app.db import connect

logger = logging.getLogger(__name__)

_TOTAL = "__total__"
_lock = threading.Lock()
_memory: dict[tuple[str, str], int] = {}


def _limits() -> tuple[int, int]:
    return (
        int(os.environ.get("DAILY_RUNS_PER_USER", "20")),
        int(os.environ.get("DAILY_RUNS_TOTAL", "100")),
    )


def _count_in_db(day: str, keys: list[tuple[str, int]]) -> str | None:
    """Count one run against every key, or none. Returns the first key that is full."""
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "CREATE TABLE IF NOT EXISTS run_quota "
                "(day DATE NOT NULL, subject TEXT NOT NULL, runs INT NOT NULL, PRIMARY KEY (day, subject))"
            )
            for subject, limit in keys:
                cur.execute(
                    "INSERT INTO run_quota (day, subject, runs) VALUES (%s, %s, 1) "
                    "ON CONFLICT (day, subject) DO UPDATE SET runs = run_quota.runs + 1 "
                    "WHERE run_quota.runs < %s RETURNING runs",
                    (day, subject, limit),
                )
                if cur.fetchone() is None:
                    conn.rollback()
                    return subject
        conn.commit()
        return None
    finally:
        conn.close()


def _count_in_memory(day: str, keys: list[tuple[str, int]]) -> str | None:
    with _lock:
        for subject, limit in keys:
            if _memory.get((day, subject), 0) >= limit:
                return subject
        for subject, _ in keys:
            _memory[(day, subject)] = _memory.get((day, subject), 0) + 1
        return None


def consume_run(subject: str) -> None:
    """Charge one run to `subject`, or raise 429. Call before any paid model work."""
    per_user, total = _limits()
    if per_user <= 0 or total <= 0:
        raise HTTPException(status_code=429, detail="New runs are currently disabled.")
    day = datetime.now(timezone.utc).date().isoformat()
    keys = [(f"user:{subject}", per_user), (_TOTAL, total)]
    try:
        full = _count_in_db(day, keys)
    except Exception as exc:
        logger.warning("quota database unavailable, counting in memory: %s", exc)
        full = _count_in_memory(day, keys)
    if full:
        whose = "The service has" if full == _TOTAL else "You have"
        raise HTTPException(
            status_code=429, detail=f"{whose} reached today's run limit. It resets at 00:00 UTC."
        )
