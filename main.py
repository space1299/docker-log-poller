import logging
import os
import time

import docker
from docker.errors import DockerException

from config import ConfigError, load_settings
from agent.log import run_log_job
from agent.status import run_status_job

logging.basicConfig(
    level=getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("agent")


def _create_docker_client():
    logger.info("creating Docker client from environment")
    dcli = docker.from_env()
    dcli.ping()
    logger.info("Docker client ready")
    return dcli


def main():
    try:
        settings = load_settings()
    except ConfigError as exc:
        logger.error("configuration error: %s", exc)
        return 1

    logging.getLogger().setLevel(
        getattr(logging, settings.log_level, logging.INFO)
    )

    logger.info("agent starting... (SERVER_ID=%s)", settings.server_id)
    logger.info("configuration loaded successfully")
    dcli = None

    while True:
        cycle_started_at = time.monotonic()
        cycle_errors = 0
        log_metrics = {
            "containers_scanned": 0,
            "rows_inserted": 0,
            "fetch_failures": 0,
            "parse_failures": 0,
        }
        status_metrics = {
            "containers_scanned": 0,
            "rows_inserted": 0,
            "stats_failures": 0,
        }

        if dcli is None:
            try:
                dcli = _create_docker_client()
            except DockerException as exc:
                cycle_errors += 1
                logger.warning("Docker client is unavailable: %s", exc)

        try:
            if dcli is not None:
                log_metrics = run_log_job(dcli, settings)
        except DockerException as exc:
            cycle_errors += 1
            dcli = None
            logger.warning("Docker became unavailable during log collection: %s", exc)
        except Exception:
            cycle_errors += 1
            logger.exception("error in run_log_job")

        try:
            if dcli is not None:
                status_metrics = run_status_job(dcli, settings, settings.server_id)
        except DockerException as exc:
            cycle_errors += 1
            dcli = None
            logger.warning("Docker became unavailable during status collection: %s", exc)
        except Exception:
            cycle_errors += 1
            logger.exception("error in run_status_job")

        cycle_duration_sec = time.monotonic() - cycle_started_at
        logger.info(
            (
                "poll cycle complete: "
                "log_containers=%s log_rows=%s log_fetch_failures=%s log_parse_failures=%s "
                "status_containers=%s status_rows=%s status_failures=%s "
                "cycle_errors=%s duration_sec=%.3f"
            ),
            log_metrics["containers_scanned"],
            log_metrics["rows_inserted"],
            log_metrics["fetch_failures"],
            log_metrics["parse_failures"],
            status_metrics["containers_scanned"],
            status_metrics["rows_inserted"],
            status_metrics["stats_failures"],
            cycle_errors,
            cycle_duration_sec,
        )

        if cycle_duration_sec > settings.poll_interval_sec:
            logger.warning(
                "poll cycle exceeded configured interval: duration_sec=%.3f interval_sec=%s",
                cycle_duration_sec,
                settings.poll_interval_sec,
            )
            sleep_sec = 0
        else:
            sleep_sec = settings.poll_interval_sec - cycle_duration_sec

        time.sleep(sleep_sec)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
