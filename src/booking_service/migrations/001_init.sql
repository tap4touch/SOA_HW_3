CREATE TABLE IF NOT EXISTS bookings (
    id TEXT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    flight_id BIGINT NOT NULL,
    passenger_name TEXT NOT NULL,
    passenger_email TEXT NOT NULL,
    seat_count INTEGER NOT NULL CHECK (seat_count > 0),
    price_kopecks BIGINT NOT NULL CHECK (price_kopecks > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    status TEXT NOT NULL CHECK (status IN ('CONFIRMED', 'CANCELLED'))
);

CREATE INDEX IF NOT EXISTS bookings_user_id_idx ON bookings (user_id);
CREATE INDEX IF NOT EXISTS bookings_flight_id_idx ON bookings (flight_id);
