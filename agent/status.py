from typing import List, Dict, Any, Optional, Tuple
import datetime as dt
import logging

from docker.client import DockerClient

from config import Settings
from util.db import insert_container_status

logger = logging.getLogger("agent.status")


def _collect_status(
    dcli: DockerClient,
    settings: Settings,
    server_id: str,
) -> Tuple[List[Dict[str, Any]], int]:
    now = dt.datetime.now(dt.timezone.utc)

    containers = _list_target_containers(dcli, settings)
    stats_failures = 0

    rows: List[Dict[str, Any]] = []
    for c in containers:
        st = c.attrs.get("State", {}) or {}
        status = c.status

        created_at = _parse_docker_time(c.attrs.get("Created"))
        started_at = _parse_docker_time(st.get("StartedAt"))

        uptime_sec: Optional[int] = None
        if status in ("running", "restarting") and started_at:
            uptime_sec = int((now - started_at).total_seconds())

        try:
            stats = c.stats(stream=False)
        except Exception:
            logger.warning(
                "failed to fetch container stats; using zeroed metrics for container=%s id=%s",
                c.name,
                c.id[:12],
            )
            cpu_usage, mem_usage, mem_bytes, rx, tx = 0.0, 0.0, 0, 0, 0
            stats_failures += 1
        else:
            cpu_usage, mem_usage, mem_bytes, rx, tx = _calc_resource(stats)

        rows.append(
            {
                "ts": now,
                "server_id": server_id,
                "container_name": c.name,
                "container_id": c.id,
                "image": c.image.tags[0] if c.image.tags else c.image.short_id,
                "created_at": created_at,
                "uptime_sec": uptime_sec,
                "status": status,
                "cpu_usage": cpu_usage,
                "mem_usage": mem_usage,
                "mem_usage_bytes": mem_bytes,
                "net_rx_bytes": rx,
                "net_tx_bytes": tx,
            }
        )

    return rows, stats_failures


def _list_target_containers(dcli: DockerClient, settings: Settings):
    containers = dcli.containers.list(all=True)

    if not settings.target_names:
        return containers

    return [c for c in containers if c.name in settings.target_names]


def run_status_job(dcli: DockerClient, settings: Settings, server_id: str) -> Dict[str, int]:
    rows, stats_failures = _collect_status(dcli, settings, server_id)
    insert_container_status(settings, rows)
    return {
        "containers_scanned": len(rows),
        "rows_inserted": len(rows),
        "stats_failures": stats_failures,
    }


def _parse_docker_time(s: Optional[str]) -> Optional[dt.datetime]:
    if not s:
        return None
    s = s.strip()
    if not s or s == "0001-01-01T00:00:00Z":
        return None

    base = s.rstrip("Z")
    if "." in base:
        base = base.split(".")[0]
    try:
        return dt.datetime.fromisoformat(base).replace(tzinfo=dt.timezone.utc)
    except Exception:
        return None


def _calc_resource(stats: Dict[str, Any]) -> Tuple[float, float, int, int, int]:
    cpu_percent: float = 0.0
    mem_percent: float = 0.0
    mem_usage_bytes: int = 0
    net_rx_bytes: int = 0
    net_tx_bytes: int = 0

    cpu_stats = stats.get("cpu_stats") or {}
    precpu_stats = stats.get("precpu_stats") or {}

    try:
        cpu_total = cpu_stats.get("cpu_usage", {}).get("total_usage", 0) or 0
        precpu_total = precpu_stats.get("cpu_usage", {}).get("total_usage", 0) or 0
        system_cpu = cpu_stats.get("system_cpu_usage", 0) or 0
        presystem_cpu = precpu_stats.get("system_cpu_usage", 0) or 0

        cpu_delta = cpu_total - precpu_total
        system_delta = system_cpu - presystem_cpu

        percpu = cpu_stats.get("cpu_usage", {}).get("percpu_usage") or []
        cores = len(percpu) if percpu else 1

        if cpu_delta > 0 and system_delta > 0:
            cpu_percent = (cpu_delta / system_delta) * cores * 100.0
    except Exception:
        cpu_percent = 0.0

    mem_stats = stats.get("memory_stats") or {}
    try:
        mem_usage_bytes = int(mem_stats.get("usage", 0) or 0)
        mem_limit = int(mem_stats.get("limit", 0) or 0)
        if mem_limit > 0:
            mem_percent = (mem_usage_bytes / mem_limit) * 100.0
    except Exception:
        mem_percent = 0.0
        mem_usage_bytes = 0

    try:
        networks = stats.get("networks") or {}
        for _iface, v in networks.items():
            net_rx_bytes += int(v.get("rx_bytes", 0) or 0)
            net_tx_bytes += int(v.get("tx_bytes", 0) or 0)
    except Exception:
        net_rx_bytes = 0
        net_tx_bytes = 0

    return cpu_percent, mem_percent, mem_usage_bytes, net_rx_bytes, net_tx_bytes
