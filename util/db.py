from typing import Iterable, Mapping, Any

import psycopg2
import psycopg2.extras

from config import Settings


def get_conn(settings: Settings):
    return psycopg2.connect(settings.pg_dsn)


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
    with get_conn(settings) as conn, conn.cursor() as cur:
        psycopg2.extras.execute_batch(cur, sql, rows, page_size=100)
        conn.commit()
