import os

POLL_INTERVAL_SEC = int(os.getenv("POLL_INTERVAL_SEC", "10"))

PG_DSN = (
    f"host={os.getenv('PGHOST')} "
    f"port={os.getenv('PGPORT')} "
    f"user={os.getenv('PGUSER')} "
    f"password={os.getenv('PGPASSWORD')} "
    f"dbname={os.getenv('PGDATABASE')}"
)

TARGET_NAMES = [
    x.strip()
    for x in os.getenv("TARGET_NAMES", "").split(",")
    if x.strip()
]

SERVER_ID = os.getenv("SERVER_ID", "unknown")