# LogScraper

LogScraper is a lightweight Python agent that polls the local Docker daemon, collects container logs and status snapshots, and stores them in PostgreSQL. The project is intentionally small: a single process, a fixed poll loop, Docker SDK access, and direct database persistence.

## Overview

The agent is designed for host-level observability in small to medium Docker environments.

- Runs as a container
- Connects to Docker through `/var/run/docker.sock`
- Polls containers on a configurable interval
- Writes log events to `container_logs`
- Writes status/resource snapshots to `container_status`

## Architecture

Runtime flow:

1. `main.py` loads and validates environment configuration.
2. The agent creates a Docker client and keeps retrying if the daemon is temporarily unavailable.
3. `agent/log.py` discovers target containers, reads logs using a per-container timestamp cursor, and writes log rows to PostgreSQL.
4. `agent/status.py` reads container metadata and resource stats, then writes a status snapshot batch to PostgreSQL.
5. The loop logs cycle metrics and sleeps until the next poll.

Key modules:

- `main.py`: process bootstrap, poll loop, Docker client lifecycle
- `config.py`: explicit environment loading and validation
- `agent/log.py`: log discovery, parsing, and checkpointed collection
- `agent/status.py`: status/resource collection
- `util/db.py`: PostgreSQL connection management, retries, and batch inserts

## Architecture Diagram

```text
+--------------------+      docker.sock       +------------------+
|  LogScraper Agent  | <--------------------> | Docker Daemon    |
|  (single process)  |                        | local containers |
+---------+----------+                        +------------------+
          |
          | batched inserts
          v
+--------------------+
| PostgreSQL         |
| container_logs     |
| container_status   |
+--------------------+
```

## Docker Socket Requirement

The agent requires access to the Docker Engine API through a mounted socket:

```yaml
volumes:
  - /var/run/docker.sock:/var/run/docker.sock:ro
```

This grants high visibility into the host's containers. Treat the socket mount as privileged access and only deploy it on trusted hosts.

## Database Schema Expectations

The repository expects two PostgreSQL tables to exist before startup.

### `container_logs`

Required columns:

- `ts`
- `server_id`
- `container_id`
- `container_name`
- `image`
- `level`
- `stream`
- `message`

Example schema:

```sql
CREATE TABLE IF NOT EXISTS container_logs (
    ts timestamptz NOT NULL,
    server_id text NOT NULL,
    container_id text NOT NULL,
    container_name text NOT NULL,
    image text,
    level text NOT NULL,
    stream text NOT NULL,
    message text NOT NULL
);
```

### `container_status`

Required columns:

- `ts`
- `server_id`
- `container_name`
- `container_id`
- `image`
- `created_at`
- `uptime_sec`
- `status`
- `cpu_usage`
- `mem_usage`
- `mem_usage_bytes`
- `net_rx_bytes`
- `net_tx_bytes`

Example schema:

```sql
CREATE TABLE IF NOT EXISTS container_status (
    ts timestamptz NOT NULL,
    server_id text NOT NULL,
    container_name text NOT NULL,
    container_id text NOT NULL,
    image text,
    created_at timestamptz,
    uptime_sec integer,
    status text NOT NULL,
    cpu_usage double precision NOT NULL,
    mem_usage double precision NOT NULL,
    mem_usage_bytes bigint NOT NULL,
    net_rx_bytes bigint NOT NULL,
    net_tx_bytes bigint NOT NULL
);
```

## Environment Variables

Required:

- `PGHOST`: PostgreSQL host
- `PGPORT`: PostgreSQL port
- `PGUSER`: PostgreSQL user
- `PGPASSWORD`: PostgreSQL password
- `PGDATABASE`: PostgreSQL database name
- `SERVER_ID`: logical identifier for the monitored host

Optional:

- `POLL_INTERVAL_SEC`: poll interval in seconds, default `30`
- `TARGET_NAMES`: comma-separated container names to include; empty means all containers
- `LOG_LEVEL`: Python log level, default `INFO`
- `DB_CONNECT_TIMEOUT_SEC`: PostgreSQL connect timeout, default `5`
- `DB_RETRY_COUNT`: retry count for DB writes, default `3`
- `DB_RETRY_BACKOFF_SEC`: linear backoff base in seconds, default `1.0`

See [.env.example](/C:/Project/LogScraper/.env.example) for a safe example.

## Local Run

Install dependencies:

```bash
pip install -r requirements.txt
```

Set environment variables, then start the agent:

```bash
python main.py
```

## Docker Run

Build the image:

```bash
docker build -t logscraper:latest .
```

Create an `.env` file from `.env.example`, then run:

```bash
docker compose -f docker-compose.example.yml up --build
```

The repository also includes a sanitized [docker-compose.yml](/C:/Project/LogScraper/docker-compose.yml) that loads settings from `.env`.

## Example Configuration

Example `.env` values:

```dotenv
PGHOST=postgres
PGPORT=5432
PGUSER=logscraper
PGPASSWORD=change-me
PGDATABASE=logscraper
SERVER_ID=example-host
POLL_INTERVAL_SEC=30
TARGET_NAMES=nginx,redis
LOG_LEVEL=INFO
DB_CONNECT_TIMEOUT_SEC=5
DB_RETRY_COUNT=3
DB_RETRY_BACKOFF_SEC=1.0
```

## Operational Behavior

- The agent uses a per-container timestamp cursor derived from existing `container_logs` rows.
- New containers without prior rows start collecting from current time.
- Log writes are batched and retried on transient PostgreSQL failures.
- If a log batch insert fails, the agent falls back to row-by-row inserts and skips only the rows that still fail.
- Docker daemon failures do not permanently terminate the process; the agent retries client creation on later cycles.
- Each poll cycle logs container counts, inserted row counts, failure counts, and total duration.

## Limitations

- Checkpointing is timestamp-based, not event-ID-based, so exact deduplication still depends on database-side strategy if strict idempotency is required.
- The agent currently stores combined log output with `stream="stdout"` for all collected lines.
- There is no built-in retention policy for PostgreSQL tables.
- Very large log bursts are still buffered in memory per container poll.

## Portfolio Notes

This repository is intended to demonstrate pragmatic DevOps engineering:

- safe public configuration handling
- explicit runtime validation
- fault-tolerant polling behavior
- bounded retry logic for infrastructure dependencies
- clear operational documentation
