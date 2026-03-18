from datetime import date, datetime, time, timezone

import grpc
from google.protobuf.timestamp_pb2 import Timestamp

from app.helpers.api_key_interceptor import ApiKeyClientInterceptor
from app.helpers.retry_interceptor import RetryInterceptor
from app.gen.flight_service.v1 import flight_service_pb2
from app.gen.flight_service.v1 import flight_service_pb2_grpc
from app.server.models.flight import Flight
from app.server.models.flight_status import FlightStatus


_PROTO_TO_MODEL_STATUS = {
    flight_service_pb2.FLIGHT_STATUS_SCHEDULED: FlightStatus.SCHEDULED,
    flight_service_pb2.FLIGHT_STATUS_DEPARTED: FlightStatus.DEPARTED,
    flight_service_pb2.FLIGHT_STATUS_CANCELLED: FlightStatus.CANCELLED,
    flight_service_pb2.FLIGHT_STATUS_COMPLETED: FlightStatus.COMPLETED,
}


def _timestamp_from_date(value: date) -> Timestamp:
    timestamp = Timestamp()
    timestamp.FromDatetime(datetime.combine(value, time.min, tzinfo=timezone.utc))
    return timestamp


def _timestamp_to_datetime(value: Timestamp) -> datetime:
    return value.ToDatetime(tzinfo=timezone.utc)


def _flight_from_proto(value: flight_service_pb2.Flight) -> Flight:
    return Flight(
        id=value.id,
        flight_num=value.flight_num,
        company=value.company,
        departure_airport_code=value.departure_airport_code,
        arrival_airport_code=value.arrival_airport_code,
        departure_time=_timestamp_to_datetime(value.departure_time),
        arrival_time=_timestamp_to_datetime(value.arrival_time),
        total_seats=value.total_seats,
        available_seats=value.available_seats,
        price_kopecks=value.price_kopecks,
        status=_PROTO_TO_MODEL_STATUS[value.status],
    )


class FlightServiceClient:
    def __init__(
        self,
        address: str,
        api_key: str,
        max_attempts: int,
        base_delay_ms: int,
    ) -> None:
        base_channel = grpc.insecure_channel(address)
        self._channel = grpc.intercept_channel(
            base_channel,
            RetryInterceptor(
                max_attempts=max_attempts,
                base_delay=base_delay_ms / 1000,
                multiplier=2.0,
            ),
            ApiKeyClientInterceptor(api_key),
        )
        self._stub = flight_service_pb2_grpc.FlightServiceStub(self._channel)

    def close(self) -> None:
        self._channel.close()

    def search_flights(
        self,
        origin: str,
        destination: str,
        departure_date: date | None,
    ) -> list[Flight]:
        request = flight_service_pb2.SearchFlightsRequest(
            origin=origin,
            destination=destination,
        )
        if departure_date is not None:
            request.date.CopyFrom(_timestamp_from_date(departure_date))

        response = self._stub.SearchFlights(request, timeout=5)
        return [_flight_from_proto(flight) for flight in response.flights]

    def get_flight(self, flight_id: int) -> Flight:
        response = self._stub.GetFlight(
            flight_service_pb2.GetFlightRequest(flight_id=flight_id),
            timeout=5,
        )
        return _flight_from_proto(response.flight)

    def reserve_seats(self, flight_id: int, seat_count: int, booking_id: str) -> None:
        self._stub.ReserveSeats(
            flight_service_pb2.ReserveSeatsRequest(
                flight_id=flight_id,
                seat_count=seat_count,
                booking_id=booking_id,
            ),
            timeout=5,
        )

    def release_reservation(self, booking_id: str) -> None:
        self._stub.ReleaseReservation(
            flight_service_pb2.ReleaseReservationRequest(booking_id=booking_id),
            timeout=5,
        )
