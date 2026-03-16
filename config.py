import os
from dataclasses import dataclass
from typing import Tuple


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    poll_interval_sec: int
    pg_host: str
    pg_port: int
    pg_user: str
    pg_password: str
    pg_database: str
    server_id: str
    target_names: Tuple[str, ...]
    log_level: str
    db_connect_timeout_sec: int
    db_retry_count: int
    db_retry_backoff_sec: float

    @property
    def pg_dsn(self) -> str:
        return (
            f"host={self.pg_host} "
            f"port={self.pg_port} "
            f"user={self.pg_user} "
            f"password={self.pg_password} "
            f"dbname={self.pg_database}"
        )


def load_settings() -> Settings:
    pg_host = _require_env("PGHOST")
    pg_port = _require_int("PGPORT")
    pg_user = _require_env("PGUSER")
    pg_password = _require_env("PGPASSWORD")
    pg_database = _require_env("PGDATABASE")
    server_id = _require_env("SERVER_ID")

    poll_interval_sec = _get_int("POLL_INTERVAL_SEC", 30, minimum=1)
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    target_names = tuple(
        value.strip()
        for value in os.getenv("TARGET_NAMES", "").split(",")
        if value.strip()
    )
    db_connect_timeout_sec = _get_int("DB_CONNECT_TIMEOUT_SEC", 5, minimum=1)
    db_retry_count = _get_int("DB_RETRY_COUNT", 3, minimum=1)
    db_retry_backoff_sec = _get_float("DB_RETRY_BACKOFF_SEC", 1.0, minimum=0.1)

    return Settings(
        poll_interval_sec=poll_interval_sec,
        pg_host=pg_host,
        pg_port=pg_port,
        pg_user=pg_user,
        pg_password=pg_password,
        pg_database=pg_database,
        server_id=server_id,
        target_names=target_names,
        log_level=log_level,
        db_connect_timeout_sec=db_connect_timeout_sec,
        db_retry_count=db_retry_count,
        db_retry_backoff_sec=db_retry_backoff_sec,
    )


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ConfigError(f"Missing required environment variable: {name}")
    return value


def _require_int(name: str) -> int:
    raw_value = _require_env(name)
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise ConfigError(
            f"Environment variable {name} must be an integer, got: {raw_value!r}"
        ) from exc

    if value <= 0:
        raise ConfigError(f"Environment variable {name} must be greater than zero")
    return value


def _get_int(name: str, default: int, minimum: int = 0) -> int:
    raw_value = os.getenv(name)
    if raw_value is None or not raw_value.strip():
        return default

    try:
        value = int(raw_value)
    except ValueError as exc:
        raise ConfigError(
            f"Environment variable {name} must be an integer, got: {raw_value!r}"
        ) from exc

    if value < minimum:
        raise ConfigError(
            f"Environment variable {name} must be greater than or equal to {minimum}"
        )
    return value


def _get_float(name: str, default: float, minimum: float = 0.0) -> float:
    raw_value = os.getenv(name)
    if raw_value is None or not raw_value.strip():
        return default

    try:
        value = float(raw_value)
    except ValueError as exc:
        raise ConfigError(
            f"Environment variable {name} must be a number, got: {raw_value!r}"
        ) from exc

    if value < minimum:
        raise ConfigError(
            f"Environment variable {name} must be greater than or equal to {minimum}"
        )
    return value
