# docker-log-poller

## Project Overview

`docker-log-poller` is the collection service in the Log Observability Platform. It runs on a Docker host, polls the local Docker Engine for container logs and runtime metrics, and writes those records to PostgreSQL for downstream querying.

This repository is intentionally focused on the producer side of the platform: collect, normalize, and persist data with minimal operational overhead.

## Role in Platform

Platform flow:

```text
Docker Host -> docker-log-poller -> PostgreSQL -> log-observability-api -> Browser / API Client
```

- This repo owns Docker polling, log parsing, status snapshots, and database writes.
- The companion API repo owns read/query endpoints, CSV export, and the web dashboard.
- Both repos stay independent, but they share table names, terminology, and documentation structure.

## Key Features

- Polls Docker logs and container status on a configurable interval
- Stores log events in `container_logs`
- Stores status and resource metrics in `container_status`
- Supports per-container filtering with `TARGET_NAMES`
- Retries transient PostgreSQL failures and keeps running if Docker becomes temporarily unavailable
- Emits poll-cycle summary logs for operational visibility

## Architecture

```text
+---------------------------+      /var/run/docker.sock      +------------------+
| docker-log-poller         | <----------------------------> | Docker Engine    |
| Python polling collector  |                                | local containers |
+-------------+-------------+                                +------------------+
              |
              | batched inserts
              v
+---------------------------+
| PostgreSQL                |
| - container_logs          |
| - container_status        |
+---------------------------+
```

Data ownership in this repo:

- Read logs from `stdout` and `stderr` for target containers
- Derive a simple log level from each message prefix
- Collect CPU, memory, uptime, and network usage snapshots
- Insert normalized rows into the shared platform database

## Directory Structure

```text
docker-log-poller/
|-- agent/
|   |-- log.py              # Log polling and normalization
|   `-- status.py           # Container status and metric collection
|-- util/
|   `-- db.py               # PostgreSQL connection and batch inserts
|-- config.py               # Environment validation and settings model
|-- main.py                 # Poll loop entrypoint
|-- Dockerfile              # Runtime image definition
|-- docker-compose.yml      # Run a prebuilt image
|-- docker-compose.example.yml
|                           # Build and run locally with Docker Compose
|-- .env.example            # Public environment template
`-- requirements.txt        # Python dependencies
```

## Environment Variables

Copy `.env.example` to `.env` and fill in the values for the target host.

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `PGHOST` | Yes | - | PostgreSQL host |
| `PGPORT` | Yes | - | PostgreSQL port |
| `PGUSER` | Yes | - | PostgreSQL user |
| `PGPASSWORD` | Yes | - | PostgreSQL password |
| `PGDATABASE` | Yes | - | PostgreSQL database name |
| `SERVER_ID` | Yes | - | Stable identifier for the monitored Docker host |
| `POLL_INTERVAL_SEC` | No | `30` | Poll interval in seconds |
| `TARGET_NAMES` | No | empty | Comma-separated container names to include; empty means all containers |
| `LOG_LEVEL` | No | `INFO` | Python log level for the poller process |
| `DB_CONNECT_TIMEOUT_SEC` | No | `5` | PostgreSQL connect timeout in seconds |
| `DB_RETRY_COUNT` | No | `3` | Retry attempts for failed database writes |
| `DB_RETRY_BACKOFF_SEC` | No | `1.0` | Linear backoff base for DB retries |
| `IMAGE_REPOSITORY` | No | `docker-log-poller` | Image name used by `docker-compose.yml` |
| `IMAGE_TAG` | No | `latest` | Image tag used by `docker-compose.yml` |

## Local Development

1. Create and activate a virtual environment.
2. Install dependencies with `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and provide PostgreSQL connection values.
4. Ensure the shared platform tables already exist in PostgreSQL.
5. Run `python main.py`.

Example:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python main.py
```

## Docker / Deployment

For local image builds:

```bash
docker compose -f docker-compose.example.yml up --build
```

For a prebuilt image:

```bash
docker compose up -d
```

Deployment notes:

- The container must mount `/var/run/docker.sock` as read-only.
- `docker-compose.example.yml` is the safest starting point for local validation.
- `docker-compose.yml` assumes the image already exists in your registry or local cache.

## Related Repository

Companion repo: [log-observability-api](https://github.com/space1299/log-observability-api)

- `docker-log-poller` writes the operational data set.
- `log-observability-api` reads the same tables and serves query/dashboard traffic.
- Each repo is usable on its own, but they are designed to read as one platform when documented together.

## Future Improvements / Notes

- Logging: each poll cycle logs container counts, inserted rows, parse failures, status failures, and cycle duration.
- Commit convention: use Conventional Commits such as `feat(poller): ...`, `fix(poller): ...`, and `docs(readme): ...`.
- Public repo readiness: keep `.env` untracked, use `.env.example` for documentation, and publish with the MIT license in this repo.
- Schema note: this service assumes `container_logs` and `container_status` already exist; it does not manage migrations.
