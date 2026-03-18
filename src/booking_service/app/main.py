from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from uuid import uuid4

import grpc
from fastapi import FastAPI, HTTPException, Query, Request, status

from app.db.database import Database
from app.db.migrations import run_migrations
from app.config import Settings, get_settings
from app.server.models.booking import Booking
from app.server.models.booking_create import BookingCreate
from app.server.models.booking_status import BookingStatus
from app.server.models.flight import Flight
from app.services.grpc_client import FlightServiceClient


def _booking_from_row(row: dict) -> Booking:
    return Booking(
        id=row["id"],
        user_id=row["user_id"],
        flight_id=row["flight_id"],
        passenger_name=row["passenger_name"],
        passenger_email=row["passenger_email"],
        seat_count=row["seat_count"],
        price_kopecks=row["price_kopecks"],
        created_at=row["created_at"],
        status=BookingStatus(row["status"]),
    )


def _http_exception_from_grpc(error: grpc.RpcError) -> HTTPException:
    details = error.details() or "flight service error"
    code = error.code()

    if code == grpc.StatusCode.INVALID_ARGUMENT:
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=details)
    if code == grpc.StatusCode.NOT_FOUND:
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=details)
    if code in {
        grpc.StatusCode.RESOURCE_EXHAUSTED,
        grpc.StatusCode.FAILED_PRECONDITION,
        grpc.StatusCode.ALREADY_EXISTS,
    }:
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=details)
    if code == grpc.StatusCode.DEADLINE_EXCEEDED:
        return HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=details)
    if code in {
        grpc.StatusCode.UNAVAILABLE,
        grpc.StatusCode.UNAUTHENTICATED,
        grpc.StatusCode.PERMISSION_DENIED,
    }:
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=details)
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=details)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    run_migrations(settings.database_url, settings.migrations_dir)

    app.state.settings = settings
    app.state.database = Database(settings.database_url)
    app.state.flight_client = FlightServiceClient(
        address=settings.flight_service_address,
        api_key=settings.service_api_key,
        max_attempts=settings.retry_max_attempts,
        base_delay_ms=settings.retry_base_delay_ms,
    )
    yield
    app.state.flight_client.close()


app = FastAPI(title="Booking Service API", version="1.0.0", lifespan=lifespan)


def _database(request: Request) -> Database:
    return request.app.state.database


def _flight_client(request: Request) -> FlightServiceClient:
    return request.app.state.flight_client


@app.get("/flights", response_model=list[Flight])
def list_flights(
    request: Request,
    origin: str = Query(...),
    destination: str = Query(...),
    departure_date: date | None = Query(default=None, alias="date"),
) -> list[Flight]:
    try:
        return _flight_client(request).search_flights(origin, destination, departure_date)
    except grpc.RpcError as error:
        raise _http_exception_from_grpc(error) from error


@app.get("/flights/{flight_id}", response_model=Flight)
def get_flight(flight_id: int, request: Request) -> Flight:
    try:
        return _flight_client(request).get_flight(flight_id)
    except grpc.RpcError as error:
        raise _http_exception_from_grpc(error) from error


@app.post("/bookings", response_model=Booking, status_code=status.HTTP_201_CREATED)
def create_booking(payload: BookingCreate, request: Request) -> Booking:
    database = _database(request)
    flight_client = _flight_client(request)
    booking_id = uuid4().hex[:10].upper()

    try:
        flight = flight_client.get_flight(payload.flight_id)
        flight_client.reserve_seats(payload.flight_id, payload.seat_count, booking_id)
    except grpc.RpcError as error:
        raise _http_exception_from_grpc(error) from error

    price_kopecks = payload.seat_count * flight.price_kopecks

    try:
        with database.connection() as connection:
            row = connection.execute(
                """
                INSERT INTO bookings (
                    id,
                    user_id,
                    flight_id,
                    passenger_name,
                    passenger_email,
                    seat_count,
                    price_kopecks,
                    created_at,
                    status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'CONFIRMED')
                RETURNING
                    id,
                    user_id,
                    flight_id,
                    passenger_name,
                    passenger_email,
                    seat_count,
                    price_kopecks,
                    created_at,
                    status
                """,
                (
                    booking_id,
                    payload.user_id,
                    payload.flight_id,
                    payload.passenger_name,
                    payload.passenger_email,
                    payload.seat_count,
                    price_kopecks,
                    datetime.now(timezone.utc),
                ),
            ).fetchone()
    except Exception as error:
        try:
            flight_client.release_reservation(booking_id)
        except grpc.RpcError:
            pass
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="failed to create booking",
        ) from error

    return _booking_from_row(row)


@app.get("/bookings/{booking_id}", response_model=Booking)
def get_booking(booking_id: str, request: Request) -> Booking:
    with _database(request).connection() as connection:
        row = connection.execute(
            """
            SELECT
                id,
                user_id,
                flight_id,
                passenger_name,
                passenger_email,
                seat_count,
                price_kopecks,
                created_at,
                status
            FROM bookings
            WHERE id = %s
            """,
            (booking_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="booking not found")

    return _booking_from_row(row)


@app.get("/bookings", response_model=list[Booking])
def list_user_bookings(request: Request, user_id: int = Query(...)) -> list[Booking]:
    with _database(request).connection() as connection:
        rows = connection.execute(
            """
            SELECT
                id,
                user_id,
                flight_id,
                passenger_name,
                passenger_email,
                seat_count,
                price_kopecks,
                created_at,
                status
            FROM bookings
            WHERE user_id = %s
            ORDER BY created_at DESC, id DESC
            """,
            (user_id,),
        ).fetchall()

    return [_booking_from_row(row) for row in rows]


@app.post("/bookings/{booking_id}/cancel", response_model=Booking)
def cancel_booking(booking_id: str, request: Request) -> Booking:
    database = _database(request)

    with database.connection() as connection:
        booking = connection.execute(
            """
            SELECT
                id,
                user_id,
                flight_id,
                passenger_name,
                passenger_email,
                seat_count,
                price_kopecks,
                created_at,
                status
            FROM bookings
            WHERE id = %s
            """,
            (booking_id,),
        ).fetchone()

    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="booking not found")
    if booking["status"] != BookingStatus.CONFIRMED.value:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="booking is not confirmed")

    try:
        _flight_client(request).release_reservation(booking_id)
    except grpc.RpcError as error:
        raise _http_exception_from_grpc(error) from error

    with database.connection() as connection:
        updated = connection.execute(
            """
            UPDATE bookings
            SET status = 'CANCELLED'
            WHERE id = %s
            RETURNING
                id,
                user_id,
                flight_id,
                passenger_name,
                passenger_email,
                seat_count,
                price_kopecks,
                created_at,
                status
            """,
            (booking_id,),
        ).fetchone()

    return _booking_from_row(updated)
