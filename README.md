# LogScraper

LogScraper는 로컬 Docker 데몬을 주기적으로 조회해 컨테이너 로그와 상태 스냅샷을 수집하고, 이를 PostgreSQL에 저장하는 경량 Python 에이전트입니다. 프로젝트 구조는 의도적으로 단순합니다. 단일 프로세스, 고정 폴링 루프, Docker SDK 접근, 직접적인 데이터베이스 저장만 사용합니다.

## 개요

이 에이전트는 소규모에서 중간 규모의 Docker 환경에서 호스트 단위 가시성을 확보하기 위해 설계되었습니다.

- 컨테이너로 실행됩니다
- `/var/run/docker.sock`을 통해 Docker에 연결합니다
- 설정 가능한 주기로 컨테이너를 폴링합니다
- 로그 이벤트를 `container_logs`에 기록합니다
- 상태/리소스 스냅샷을 `container_status`에 기록합니다

## 아키텍처

런타임 흐름:

1. `main.py`가 환경 설정을 불러오고 검증합니다.
2. 에이전트가 Docker 클라이언트를 생성하며, 데몬이 일시적으로 사용할 수 없으면 계속 재시도합니다.
3. `agent/log.py`가 대상 컨테이너를 찾고, 컨테이너별 타임스탬프 커서를 사용해 로그를 읽은 뒤 PostgreSQL에 저장합니다.
4. `agent/status.py`가 컨테이너 메타데이터와 리소스 통계를 읽고, 상태 스냅샷 배치를 PostgreSQL에 저장합니다.
5. 메인 루프는 사이클 메트릭을 기록하고 다음 폴링 시점까지 대기합니다.

핵심 모듈:

- `main.py`: 프로세스 시작, 폴링 루프, Docker 클라이언트 생명주기 관리
- `config.py`: 명시적인 환경 변수 로딩 및 검증
- `agent/log.py`: 로그 탐색, 파싱, 체크포인트 기반 수집
- `agent/status.py`: 상태/리소스 수집
- `util/db.py`: PostgreSQL 연결 관리, 재시도, 배치 삽입

## 아키텍처 다이어그램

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

## Docker 소켓 요구사항

에이전트는 마운트된 소켓을 통해 Docker Engine API에 접근할 수 있어야 합니다.

```yaml
volumes:
  - /var/run/docker.sock:/var/run/docker.sock:ro
```

이 설정은 호스트의 컨테이너에 대한 높은 수준의 가시성을 제공합니다. 소켓 마운트는 권한이 높은 접근으로 간주하고, 신뢰할 수 있는 호스트에서만 배포해야 합니다.

## 데이터베이스 스키마 요구사항

이 저장소는 시작 전에 두 개의 PostgreSQL 테이블이 이미 존재한다고 가정합니다.

### `container_logs`

필수 컬럼:

- `ts`
- `server_id`
- `container_id`
- `container_name`
- `image`
- `level`
- `stream`
- `message`

예시 스키마:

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

필수 컬럼:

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

예시 스키마:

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

## 환경 변수

필수:

- `PGHOST`: PostgreSQL 호스트
- `PGPORT`: PostgreSQL 포트
- `PGUSER`: PostgreSQL 사용자
- `PGPASSWORD`: PostgreSQL 비밀번호
- `PGDATABASE`: PostgreSQL 데이터베이스 이름
- `SERVER_ID`: 모니터링 대상 호스트의 논리 식별자

선택:

- `POLL_INTERVAL_SEC`: 폴링 주기(초), 기본값 `30`
- `TARGET_NAMES`: 포함할 컨테이너 이름 목록(쉼표 구분), 비워두면 모든 컨테이너 대상
- `LOG_LEVEL`: Python 로그 레벨, 기본값 `INFO`
- `DB_CONNECT_TIMEOUT_SEC`: PostgreSQL 연결 타임아웃, 기본값 `5`
- `DB_RETRY_COUNT`: DB 쓰기 재시도 횟수, 기본값 `3`
- `DB_RETRY_BACKOFF_SEC`: 선형 백오프 기준 초 단위 값, 기본값 `1.0`

안전한 예시는 [.env.example](/C:/Project/LogScraper/.env.example)를 참고하세요.

## 로컬 실행

먼저 의존성을 설치합니다.

```bash
pip install -r requirements.txt
```

환경 변수를 설정한 뒤 에이전트를 실행합니다.

```bash
python main.py
```

## Docker 실행

이미지를 빌드합니다.

```bash
docker build -t logscraper:latest .
```

`.env.example`을 기반으로 `.env` 파일을 만든 뒤 실행합니다.

```bash
docker compose -f docker-compose.example.yml up --build
```

이 저장소에는 `.env`를 읽어 설정을 불러오는 정리된 [docker-compose.yml](/C:/Project/LogScraper/docker-compose.yml)도 포함되어 있습니다.

## 예시 설정

`.env` 값 예시:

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

## 동작 방식

- 에이전트는 기존 `container_logs` 행을 기준으로 컨테이너별 타임스탬프 커서를 사용합니다.
- 기존 수집 이력이 없는 새 컨테이너는 현재 시점부터 수집을 시작합니다.
- 로그 쓰기는 배치 단위로 처리되며, 일시적인 PostgreSQL 장애 시 재시도합니다.
- 로그 배치 삽입이 실패하면 행 단위 삽입으로 전환하고, 끝까지 실패하는 행만 건너뜁니다.
- Docker 데몬 장애가 발생해도 프로세스가 영구 종료되지 않으며, 이후 사이클에서 클라이언트 생성을 다시 시도합니다.
- 각 폴링 사이클마다 컨테이너 수, 삽입된 행 수, 실패 수, 전체 소요 시간을 로그로 남깁니다.

## 제한 사항

- 체크포인트는 이벤트 ID가 아니라 타임스탬프 기반이므로, 엄격한 멱등성이 필요하다면 정확한 중복 제거는 여전히 DB 측 전략에 의존합니다.
- 현재 에이전트는 수집한 모든 로그 라인을 `stream="stdout"`으로 저장합니다.
- PostgreSQL 테이블에 대한 내장 보관 정책은 없습니다.
- 매우 큰 로그 폭주가 발생하면 컨테이너별 폴링 중 메모리에 버퍼링됩니다.