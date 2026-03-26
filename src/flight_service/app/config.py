from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str
    redis_url: str
    grpc_port: int
    service_api_key: str
    cache_ttl_seconds: int
    migrations_dir: Path


def get_settings() -> Settings:
    app_dir = Path(__file__).resolve().parent
    return Settings(
        database_url=os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5433/flights"),
        redis_url=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        grpc_port=int(os.getenv("GRPC_PORT", "50051")),
        service_api_key=os.getenv("SERVICE_API_KEY", "secret-key"),
        cache_ttl_seconds=int(os.getenv("CACHE_TTL_SECONDS", "300")),
        migrations_dir=app_dir.parent / "migrations",
    )
