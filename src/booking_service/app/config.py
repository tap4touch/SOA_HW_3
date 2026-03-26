from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str
    flight_service_address: str
    service_api_key: str
    http_port: int
    retry_max_attempts: int
    retry_base_delay_ms: int
    migrations_dir: Path


def get_settings() -> Settings:
    app_dir = Path(__file__).resolve().parent
    return Settings(
        database_url=os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5434/bookings"),
        flight_service_address=os.getenv("FLIGHT_SERVICE_ADDRESS", "localhost:50051"),
        service_api_key=os.getenv("SERVICE_API_KEY", "secret-key"),
        http_port=int(os.getenv("HTTP_PORT", "8000")),
        retry_max_attempts=int(os.getenv("RETRY_MAX_ATTEMPTS", "3")),
        retry_base_delay_ms=int(os.getenv("RETRY_BASE_DELAY_MS", "100")),
        migrations_dir=app_dir.parent / "migrations",
    )
