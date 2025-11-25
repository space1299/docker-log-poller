from datetime import datetime, timezone
from typing import Optional
import time
import re
import logging
import os

import psycopg2
import docker

from config import PG_DSN, POLL_INTERVAL_SEC, TARGET_NAMES, SERVER_ID

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("logscraper")


_LEVEL_PREFIX = re.compile(
    r"^\s*\[?(INFO|WARN|WARNING|ERROR|ERR|DEBUG)\]?\s*[:\-]?\s*",
    re.I,
)


def detect_level(msg: str) -> str:
    if not msg:
        return "INFO"

    m = _LEVEL_PREFIX.match(msg)
    if not m:
        return "INFO"

    t = m.group(1).upper()
    if t in ("WARN", "WARNING"):
        return "WARN"
    if t in ("ERR", "ERROR"):
        return "ERROR"
    if t == "DEBUG":
        return "DEBUG"
    return "INFO"


def get_pg_conn():
    logger.info("connecting to Postgres")
    conn = psycopg2.connect(PG_DSN)
    logger.info("Postgres connected")
    return conn


def get_docker_client():
    logger.info("creating Docker client from environment")
    dcli = docker.from_env()
    logger.info("Docker client ready")
    return dcli


def load_last_ts(pg_conn) -> Optional[datetime]:
    with pg_conn.cursor() as cur:
        cur.execute("SELECT MAX(ts) FROM container_logs")
        row = cur.fetchone()
        if row and row[0] is not None:
            return row[0]
    return None


def list_target_containers(dcli):
    containers = dcli.containers.list()

    if not TARGET_NAMES:
        return containers

    filtered = [c for c in containers if c.name in TARGET_NAMES]
    return filtered


def collect_logs_once(dcli, pg_conn, last_ts: Optional[datetime]) -> datetime:
    containers = list_target_containers(dcli)
    logger.debug("target containers: %s", [c.name for c in containers])

    if last_ts is None:
        base_since = datetime.now(timezone.utc)
    else:
        base_since = last_ts

    max_ts = last_ts or base_since

    for c in containers:
        cname = c.name
        logger.debug("collecting logs from container=%s id=%s", cname, c.id[:12])

        try:
            raw = c.logs(
                since=base_since,
                stdout=True,
                stderr=True,
                timestamps=True,
            )
        except Exception:
            logger.exception("failed to fetch logs from container=%s", cname)
            continue

        lines = raw.decode("utf-8", errors="replace").splitlines()
        if not lines:
            continue

        with pg_conn.cursor() as cur:
            for line in lines:
                try:
                    ts_str, msg = line.split(" ", 1)
                except ValueError:
                    ts = datetime.now(timezone.utc)
                    msg = line
                else:
                    ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))

                level = detect_level(msg)

                image_tag = c.image.tags[0] if c.image.tags else None

                cur.execute(
                    """
                    INSERT INTO container_logs
                        (ts, server_id, container_id, container_name, image, level, stream, message)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        ts,
                        SERVER_ID,
                        c.id,
                        cname,
                        image_tag,
                        level,
                        "stdout",
                        msg,
                    ),
                )

                if ts > max_ts:
                    max_ts = ts

        pg_conn.commit()
        logger.debug("committed logs for container=%s up to ts=%s", cname, max_ts)

    return max_ts


def main():
    logger.info("logscraper starting... (SERVER_ID=%s)", SERVER_ID)

    dcli = get_docker_client()
    pg_conn = get_pg_conn()

    last_ts = load_last_ts(pg_conn)
    logger.info("initial last_ts from DB: %s", last_ts)

    try:
        while True:
            try:
                last_ts = collect_logs_once(dcli, pg_conn, last_ts)
                logger.debug("collect_logs_once done, last_ts=%s", last_ts)
            except Exception:
                logger.exception("error in collect_logs_once")

            time.sleep(POLL_INTERVAL_SEC)
    finally:
        pg_conn.close()
        logger.info("Postgres connection closed")


if __name__ == "__main__":
    main()
