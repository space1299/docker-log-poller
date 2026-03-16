import logging
import os
import sys
import time

import docker

from config import ConfigError, load_settings
from agent.log import run_log_job
from agent.status import run_status_job

logging.basicConfig(
    level=getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("agent")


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
    logger.info("creating Docker client from environment")
    dcli = docker.from_env()
    logger.info("Docker client ready")

    while True:
        try:
            run_log_job(dcli, settings)
        except Exception:
            logger.exception("error in run_log_job")

        try:
            run_status_job(dcli, settings, settings.server_id)
        except Exception:
            logger.exception("error in run_status_job")

        time.sleep(settings.poll_interval_sec)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
