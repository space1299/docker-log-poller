from typing import Iterable, Mapping, Any
import logging
import time

import psycopg2
import psycopg2.extras

from config import Settings

logger = logging.getLogger("agent.db")


def get_conn(settings: Settings):
    return psycopg2.connect(
        settings.pg_dsn,
        connect_timeout=settings.db_connect_timeout_sec,
    )


def insert_container_logs(settings: Settings, rows: Iterable[Mapping[str, Any]]) -> int:
    rows = list(rows)
    if not rows:
        return 0

    sql = """
    INSERT INTO container_logs (
        ts,
        server_id,
        container_id,
        container_name,
        image,
        level,
        stream,
        message
    )
    VALUES (
        %(ts)s,
        %(server_id)s,
        %(container_id)s,
        %(container_name)s,
        %(image)s,
        %(level)s,
        %(stream)s,
        %(message)s
    )
    """

    def _write_batch() -> int:
        with get_conn(settings) as conn, conn.cursor() as cur:
            psycopg2.extras.execute_batch(cur, sql, rows, page_size=100)
            conn.commit()
        return len(rows)

    try:
        return _run_with_retry(settings, "insert container logs batch", _write_batch)
    except psycopg2.Error:
        logger.exception(
            "batch insert failed for container logs; falling back to row-by-row inserts"
        )
        return _insert_rows_individually(settings, sql, rows)


def insert_container_status(settings: Settings, rows: Iterable[Mapping[str, Any]]) -> None:
    rows = list(rows)
    if not rows:
        return

    sql = """
    INSERT INTO container_status (
        ts,
        server_id,
        container_name,
        container_id,
        image,
        created_at,
        uptime_sec,
        status,
        cpu_usage,
        mem_usage,
        mem_usage_bytes,
        net_rx_bytes,
        net_tx_bytes
    )
    VALUES (
        COALESCE(%(ts)s, now()),
        %(server_id)s,
        %(container_name)s,
        %(container_id)s,
        %(image)s,
        %(created_at)s,
        %(uptime_sec)s,
        %(status)s,
        %(cpu_usage)s,
        %(mem_usage)s,
        %(mem_usage_bytes)s,
        %(net_rx_bytes)s,
        %(net_tx_bytes)s
    )
    """
    def _write_batch() -> None:
        with get_conn(settings) as conn, conn.cursor() as cur:
            psycopg2.extras.execute_batch(cur, sql, rows, page_size=100)
            conn.commit()

    _run_with_retry(settings, "insert container status batch", _write_batch)


def _insert_rows_individually(
    settings: Settings,
    sql: str,
    rows: Iterable[Mapping[str, Any]],
) -> int:
    inserted = 0
    with get_conn(settings) as conn, conn.cursor() as cur:
        for row in rows:
            try:
                cur.execute(sql, row)
            except psycopg2.Error:
                conn.rollback()
                logger.exception(
                    "failed to insert a container log row; skipping row",
                    extra={"container_id": row.get("container_id")},
                )
                continue

            conn.commit()
            inserted += 1

    return inserted


def _run_with_retry(settings: Settings, operation_name: str, func):
    last_error = None

    for attempt in range(1, settings.db_retry_count + 1):
        try:
            return func()
        except psycopg2.Error as exc:
            last_error = exc
            logger.warning(
                "database operation failed: operation=%s attempt=%s/%s error=%s",
                operation_name,
                attempt,
                settings.db_retry_count,
                exc,
            )
            if attempt == settings.db_retry_count:
                break
            time.sleep(settings.db_retry_backoff_sec * attempt)

    assert last_error is not None
    raise last_error
