import logging
import os
import time

import docker

from config import POLL_INTERVAL_SEC, SERVER_ID
from agent.log import run_log_job
from agent.status import run_status_job

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("agent")


def main():
    logger.info("agent starting... (SERVER_ID=%s)", SERVER_ID)

    logger.info("creating Docker client from environment")
    dcli = docker.from_env()
    logger.info("Docker client ready")

    while True:
        try:
            run_log_job(dcli)
        except Exception:
            logger.exception("error in run_log_job")

        try:
            run_status_job(dcli, SERVER_ID)
        except Exception:
            logger.exception("error in run_status_job")

        time.sleep(POLL_INTERVAL_SEC)


if __name__ == "__main__":
    main()
