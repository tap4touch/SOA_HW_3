from concurrent import futures

import grpc

from app.config import get_settings
from app.db.database import Database
from app.db.migrations import run_migrations
from app.gen.flight_service.v1 import flight_service_pb2_grpc
from app.services.cache import FlightCache
from app.services.flight_service import FlightServiceApi


def serve() -> None:
    settings = get_settings()
    run_migrations(settings.database_url, settings.migrations_dir)

    database = Database(settings.database_url)
    cache = FlightCache(settings.redis_url, settings.cache_ttl_seconds)
    service = FlightServiceApi(database=database, cache=cache, api_key=settings.service_api_key)

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    flight_service_pb2_grpc.add_FlightServiceServicer_to_server(service, server)
    server.add_insecure_port(f"[::]:{settings.grpc_port}")
    server.start()
    print(f"[flight-service] gRPC server started on port {settings.grpc_port}", flush=True)
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
