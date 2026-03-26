from datetime import date

import redis

from app.gen.flight_service.v1 import flight_service_pb2


class FlightCache:
    def __init__(self, redis_url: str, ttl_seconds: int) -> None:
        self._client = redis.Redis.from_url(redis_url, decode_responses=False)
        self._ttl_seconds = ttl_seconds

    def _search_key(self, origin: str, destination: str, departure_date: date | None) -> str:
        date_part = departure_date.isoformat() if departure_date is not None else "all"
        return f"search:{origin}:{destination}:{date_part}"

    def get_flight(self, flight_id: int) -> flight_service_pb2.GetFlightResponse | None:
        payload = self._client.get(f"flight:{flight_id}")
        if payload is None:
            print(f"[flight-service] cache miss flight:{flight_id}", flush=True)
            return None

        print(f"[flight-service] cache hit flight:{flight_id}", flush=True)
        response = flight_service_pb2.GetFlightResponse()
        response.ParseFromString(payload)
        return response

    def set_flight(self, flight_id: int, response: flight_service_pb2.GetFlightResponse) -> None:
        self._client.setex(f"flight:{flight_id}", self._ttl_seconds, response.SerializeToString())

    def get_search(
        self,
        origin: str,
        destination: str,
        departure_date: date | None,
    ) -> flight_service_pb2.SearchFlightsResponse | None:
        key = self._search_key(origin, destination, departure_date)
        payload = self._client.get(key)
        if payload is None:
            print(f"[flight-service] cache miss {key}", flush=True)
            return None

        print(f"[flight-service] cache hit {key}", flush=True)
        response = flight_service_pb2.SearchFlightsResponse()
        response.ParseFromString(payload)
        return response

    def set_search(
        self,
        origin: str,
        destination: str,
        departure_date: date | None,
        response: flight_service_pb2.SearchFlightsResponse,
    ) -> None:
        key = self._search_key(origin, destination, departure_date)
        self._client.setex(key, self._ttl_seconds, response.SerializeToString())

    def invalidate_flight(
        self,
        flight_id: int,
        origin: str,
        destination: str,
        departure_date: date,
    ) -> None:
        self._client.delete(
            f"flight:{flight_id}",
            self._search_key(origin, destination, departure_date),
            self._search_key(origin, destination, None),
        )
