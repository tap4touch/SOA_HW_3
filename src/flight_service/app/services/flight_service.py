from datetime import timezone

import grpc
from google.protobuf.timestamp_pb2 import Timestamp

from app.db.database import Database
from app.gen.flight_service.v1 import flight_service_pb2
from app.gen.flight_service.v1 import flight_service_pb2_grpc
from app.services.cache import FlightCache


_FLIGHT_STATUS_TO_PROTO = {
    "SCHEDULED": flight_service_pb2.FLIGHT_STATUS_SCHEDULED,
    "DEPARTED": flight_service_pb2.FLIGHT_STATUS_DEPARTED,
    "CANCELLED": flight_service_pb2.FLIGHT_STATUS_CANCELLED,
    "COMPLETED": flight_service_pb2.FLIGHT_STATUS_COMPLETED,
}

_RESERVATION_STATUS_TO_PROTO = {
    "ACTIVE": flight_service_pb2.RESERVATION_STATUS_ACTIVE,
    "RELEASED": flight_service_pb2.RESERVATION_STATUS_RELEASED,
    "EXPIRED": flight_service_pb2.RESERVATION_STATUS_EXPIRED,
}


def _to_timestamp(value) -> Timestamp:
    timestamp = Timestamp()
    timestamp.FromDatetime(value.astimezone(timezone.utc))
    return timestamp


class FlightServiceApi(flight_service_pb2_grpc.FlightServiceServicer):
    def __init__(self, database: Database, cache: FlightCache, api_key: str) -> None:
        self._database = database
        self._cache = cache
        self._api_key = api_key

    def _require_auth(self, context: grpc.ServicerContext) -> None:
        metadata = dict(context.invocation_metadata())
        if metadata.get("x-api-key") != self._api_key:
            context.abort(grpc.StatusCode.UNAUTHENTICATED, "invalid api key")

    def _flight_message(self, row: dict) -> flight_service_pb2.Flight:
        return flight_service_pb2.Flight(
            id=row["id"],
            flight_num=row["flight_num"],
            company=row["company"],
            departure_airport_code=row["departure_airport_code"],
            arrival_airport_code=row["arrival_airport_code"],
            departure_time=_to_timestamp(row["departure_time"]),
            arrival_time=_to_timestamp(row["arrival_time"]),
            total_seats=row["total_seats"],
            available_seats=row["available_seats"],
            price_kopecks=row["price_kopecks"],
            status=_FLIGHT_STATUS_TO_PROTO[row["status"]],
        )

    def _reservation_message(self, row: dict) -> flight_service_pb2.SeatReservation:
        return flight_service_pb2.SeatReservation(
            id=row["id"],
            flight_id=row["flight_id"],
            booking_id=row["booking_id"],
            seat_count=row["seat_count"],
            status=_RESERVATION_STATUS_TO_PROTO[row["status"]],
            created_at=_to_timestamp(row["created_at"]),
        )

    def SearchFlights(self, request, context):  # type: ignore[override]
        self._require_auth(context)

        departure_date = None
        if request.HasField("date"):
            departure_date = request.date.ToDatetime(tzinfo=timezone.utc).date()

        cached = self._cache.get_search(request.origin, request.destination, departure_date)
        if cached is not None:
            return cached

        query = """
            SELECT
                id,
                flight_num,
                company,
                departure_airport_code,
                arrival_airport_code,
                departure_time,
                arrival_time,
                total_seats,
                available_seats,
                price_kopecks,
                status
            FROM flights
            WHERE departure_airport_code = %s
              AND arrival_airport_code = %s
              AND status = 'SCHEDULED'
        """
        params: list[object] = [request.origin, request.destination]
        if departure_date is not None:
            query += " AND departure_time::date = %s"
            params.append(departure_date)
        query += " ORDER BY departure_time, id"

        with self._database.connection() as connection:
            rows = connection.execute(query, params).fetchall()

        response = flight_service_pb2.SearchFlightsResponse(
            flights=[self._flight_message(row) for row in rows]
        )
        self._cache.set_search(request.origin, request.destination, departure_date, response)
        return response

    def GetFlight(self, request, context):  # type: ignore[override]
        self._require_auth(context)

        cached = self._cache.get_flight(request.flight_id)
        if cached is not None:
            return cached

        with self._database.connection() as connection:
            row = connection.execute(
                """
                SELECT
                    id,
                    flight_num,
                    company,
                    departure_airport_code,
                    arrival_airport_code,
                    departure_time,
                    arrival_time,
                    total_seats,
                    available_seats,
                    price_kopecks,
                    status
                FROM flights
                WHERE id = %s
                """,
                (request.flight_id,),
            ).fetchone()

        if row is None:
            context.abort(grpc.StatusCode.NOT_FOUND, "flight not found")

        response = flight_service_pb2.GetFlightResponse(flight=self._flight_message(row))
        self._cache.set_flight(request.flight_id, response)
        return response

    def ReserveSeats(self, request, context):  # type: ignore[override]
        self._require_auth(context)

        updated_flight = None
        reservation = None

        with self._database.connection() as connection:
            with connection.transaction():
                existing = connection.execute(
                    """
                    SELECT
                        id,
                        flight_id,
                        booking_id,
                        seat_count,
                        status,
                        created_at
                    FROM seat_reservations
                    WHERE booking_id = %s
                    """,
                    (request.booking_id,),
                ).fetchone()
                if existing is not None:
                    return flight_service_pb2.ReserveSeatsResponse(
                        reservation=self._reservation_message(existing)
                    )

                flight = connection.execute(
                    """
                    SELECT
                        id,
                        flight_num,
                        company,
                        departure_airport_code,
                        arrival_airport_code,
                        departure_time,
                        arrival_time,
                        total_seats,
                        available_seats,
                        price_kopecks,
                        status
                    FROM flights
                    WHERE id = %s
                    FOR UPDATE
                    """,
                    (request.flight_id,),
                ).fetchone()

                if flight is None:
                    context.abort(grpc.StatusCode.NOT_FOUND, "flight not found")
                if flight["available_seats"] < request.seat_count:
                    context.abort(grpc.StatusCode.RESOURCE_EXHAUSTED, "not enough seats")

                inserted = connection.execute(
                    """
                    INSERT INTO seat_reservations (
                        flight_id,
                        booking_id,
                        seat_count,
                        status,
                        created_at
                    )
                    VALUES (%s, %s, %s, 'ACTIVE', NOW())
                    ON CONFLICT (booking_id) DO NOTHING
                    RETURNING
                        id,
                        flight_id,
                        booking_id,
                        seat_count,
                        status,
                        created_at
                    """,
                    (request.flight_id, request.booking_id, request.seat_count),
                ).fetchone()

                if inserted is None:
                    existing = connection.execute(
                        """
                        SELECT
                            id,
                            flight_id,
                            booking_id,
                            seat_count,
                            status,
                            created_at
                        FROM seat_reservations
                        WHERE booking_id = %s
                        """,
                        (request.booking_id,),
                    ).fetchone()
                    return flight_service_pb2.ReserveSeatsResponse(
                        reservation=self._reservation_message(existing)
                    )

                connection.execute(
                    """
                    UPDATE flights
                    SET available_seats = available_seats - %s
                    WHERE id = %s
                    """,
                    (request.seat_count, request.flight_id),
                )

                updated_flight = dict(flight)
                updated_flight["available_seats"] = flight["available_seats"] - request.seat_count
                reservation = inserted

        self._cache.invalidate_flight(
            flight_id=updated_flight["id"],
            origin=updated_flight["departure_airport_code"],
            destination=updated_flight["arrival_airport_code"],
            departure_date=updated_flight["departure_time"].date(),
        )
        return flight_service_pb2.ReserveSeatsResponse(
            reservation=self._reservation_message(reservation)
        )

    def ReleaseReservation(self, request, context):  # type: ignore[override]
        self._require_auth(context)

        updated_flight = None
        updated_reservation = None

        with self._database.connection() as connection:
            with connection.transaction():
                reservation = connection.execute(
                    """
                    SELECT
                        id,
                        flight_id,
                        booking_id,
                        seat_count,
                        status,
                        created_at
                    FROM seat_reservations
                    WHERE booking_id = %s
                    FOR UPDATE
                    """,
                    (request.booking_id,),
                ).fetchone()

                if reservation is None:
                    context.abort(grpc.StatusCode.NOT_FOUND, "reservation not found")
                if reservation["status"] != "ACTIVE":
                    return flight_service_pb2.ReleaseReservationResponse(
                        reservation=self._reservation_message(reservation)
                    )

                flight = connection.execute(
                    """
                    SELECT
                        id,
                        flight_num,
                        company,
                        departure_airport_code,
                        arrival_airport_code,
                        departure_time,
                        arrival_time,
                        total_seats,
                        available_seats,
                        price_kopecks,
                        status
                    FROM flights
                    WHERE id = %s
                    FOR UPDATE
                    """,
                    (reservation["flight_id"],),
                ).fetchone()

                connection.execute(
                    """
                    UPDATE flights
                    SET available_seats = available_seats + %s
                    WHERE id = %s
                    """,
                    (reservation["seat_count"], reservation["flight_id"]),
                )
                updated_reservation = connection.execute(
                    """
                    UPDATE seat_reservations
                    SET status = 'RELEASED'
                    WHERE id = %s
                    RETURNING
                        id,
                        flight_id,
                        booking_id,
                        seat_count,
                        status,
                        created_at
                    """,
                    (reservation["id"],),
                ).fetchone()

                updated_flight = dict(flight)
                updated_flight["available_seats"] = flight["available_seats"] + reservation["seat_count"]

        self._cache.invalidate_flight(
            flight_id=updated_flight["id"],
            origin=updated_flight["departure_airport_code"],
            destination=updated_flight["arrival_airport_code"],
            departure_date=updated_flight["departure_time"].date(),
        )
        return flight_service_pb2.ReleaseReservationResponse(
            reservation=self._reservation_message(updated_reservation)
        )
