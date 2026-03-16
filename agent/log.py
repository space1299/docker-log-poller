from datetime import datetime, timezone
from typing import Optional, Dict
import logging
import re

from docker.client import DockerClient

from config import Settings
from util.db import get_conn

logger = logging.getLogger("agent.log")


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


def _load_last_ts(conn) -> Optional[datetime]:
    with conn.cursor() as cur:
        cur.execute("SELECT MAX(ts) FROM container_logs")
        row = cur.fetchone()
        if row and row[0] is not None:
            return row[0]
    return None


def _list_target_containers(dcli: DockerClient, settings: Settings):
    containers = dcli.containers.list()

    if not settings.target_names:
        return containers

    filtered = [c for c in containers if c.name in settings.target_names]
    return filtered


def run_log_job(dcli: DockerClient, settings: Settings) -> Dict[str, int]:
    logger.debug("log job started")
    rows_inserted = 0
    fetch_failures = 0

    with get_conn(settings) as conn:
        last_ts = _load_last_ts(conn)
        logger.debug("last_ts from DB: %s", last_ts)

        if last_ts is None:
            base_since = datetime.now(timezone.utc)
        else:
            base_since = last_ts

        containers = _list_target_containers(dcli, settings)
        logger.debug("target containers: %s", [c.name for c in containers])

        with conn.cursor() as cur:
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
                    fetch_failures += 1
                    continue

                lines = raw.decode("utf-8", errors="replace").splitlines()
                if not lines:
                    continue

                image_tag = c.image.tags[0] if c.image.tags else None

                for line in lines:
                    try:
                        ts_str, msg = line.split(" ", 1)
                    except ValueError:
                        ts = datetime.now(timezone.utc)
                        msg = line
                    else:
                        ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))

                    level = detect_level(msg)

                    cur.execute(
                        """
                        INSERT INTO container_logs
                            (ts, server_id, container_id, container_name, image, level, stream, message)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            ts,
                            settings.server_id,
                            c.id,
                            cname,
                            image_tag,
                            level,
                            "stdout",
                            msg,
                        ),
                    )
                    rows_inserted += 1

        conn.commit()
        logger.debug("log job committed")
    logger.debug("log job finished")
    return {
        "containers_scanned": len(containers),
        "rows_inserted": rows_inserted,
        "fetch_failures": fetch_failures,
    }
