from datetime import datetime, timezone
from typing import Optional
import time
import re

import psycopg2
import docker

from config import PG_DSN, POLL_INTERVAL_SEC, TARGET_NAMES

_LEVEL_PREFIX = re.compile(r"^\s*\[?(INFO|WARN|WARNING|ERROR|ERR|DEBUG)\]?", re.I)


def load_last_ts(pg_conn) -> Optional[datetime]:
    with pg_conn.cursor() as cur:
        cur.execute("SELECT MAX(ts) FROM container_logs")
        row = cur.fetchone()
        if row and row[0] is not None:
            return row[0]
    return None

def detect_level(msg: str) -> str:

    if not msg:
        return "INFO"

    m = _LEVEL_PREFIX.match(msg)
    if m:
        t = m.group(1).upper()
        if t in ("WARN", "WARNING"):
            return "WARN"
        if t in ("ERR", "ERROR"):
            return "ERROR"
        if t == "DEBUG":
            return "DEBUG"
        return "INFO"

    low = msg.lower()
    if "error" in low:
        return "ERROR"
    if "warning" in low or "warn" in low:
        return "WARN"
    return "INFO"


def get_docker_client():
    return docker.from_env()


def get_pg_conn():
    return psycopg2.connect(PG_DSN)


def list_target_containers(dcli):
    containers = dcli.containers.list()

    if not TARGET_NAMES:
        return containers

    filtered = [c for c in containers if c.name in TARGET_NAMES]
    return filtered


def collect_logs_once(dcli, pg_conn, last_ts: Optional[datetime]) -> datetime:
    containers = list_target_containers(dcli)

    if last_ts is None:
        base_since = datetime.now(timezone.utc)
    else:
        base_since = last_ts

    max_ts = last_ts or base_since

    for c in containers:
        cname = c.name

        raw = c.logs(
            since=base_since,
            stdout=True,
            stderr=True,
            timestamps=True,
        )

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

                cur.execute(
                    """
                    INSERT INTO container_logs
                        (ts, container_id, container_name, image, level, stream, message)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        ts,
                        c.id,
                        cname,
                        c.image.tags[0] if c.image.tags else None,
                        level,
                        "stdout",
                        msg,
                    ),
                )

                if ts > max_ts:
                    max_ts = ts

        pg_conn.commit()

    return max_ts


def main():
    print("[worker] starting...", flush=True)
    dcli = get_docker_client()
    print("[worker] docker client ready", flush=True)
    pg_conn = get_pg_conn()
    print("[worker] postgres connected", flush=True)

    last_ts = load_last_ts(pg_conn)
    print(f"[worker] initial last_ts from DB: {last_ts}", flush=True)

    try:
        while True:
            try:
                last_ts = collect_logs_once(dcli, pg_conn, last_ts)
                print(f"[worker]collect_logs_once")
            except Exception as e:
                print(f"[worker] error in collect_logs_once: {e}", flush=True)
            time.sleep(POLL_INTERVAL_SEC)
    finally:
        pg_conn.close()
        print("[worker] postgres connection closed", flush=True)


if __name__ == "__main__":
    main()
