INSERT INTO flights (
    company,
    flight_num,
    departure_airport_code,
    arrival_airport_code,
    departure_time,
    arrival_time,
    total_seats,
    available_seats,
    price_kopecks,
    status
)
VALUES
    ('Aeroflot', 'SU1001', 'SVO', 'LED', '2026-03-01 08:00:00+03:00', '2026-03-01 09:25:00+03:00', 180, 180, 500000, 'SCHEDULED'),
    ('Aeroflot', 'SU1001', 'LED', 'SVO', '2026-03-02 16:10:00+03:00', '2026-03-02 17:35:00+03:00', 180, 172, 520000, 'SCHEDULED'),
    ('Aeroflot', 'SU1001', 'VKO', 'SLY', '2026-03-04 05:40:00+03:00', '2026-03-04 11:10:00+05:00', 180, 180, 910000, 'SCHEDULED'),
    ('Aeroflot', 'SU1001', 'SLY', 'SVO', '2026-03-05 11:30:00+05:00', '2026-03-05 13:00:00+03:00', 180, 165, 930000, 'SCHEDULED'),
    ('Aeroflot', 'SU1001', 'SVO', 'SLY', '2026-03-07 20:15:00+03:00', '2026-03-08 01:45:00+05:00', 180, 0, 980000, 'DEPARTED'),
    ('S7 Airlines','S71011', 'DME', 'LED', '2026-03-03 10:30:00+03:00', '2026-03-03 12:05:00+03:00', 170, 170, 470000, 'SCHEDULED'),
    ('S7 Airlines','S71011', 'LED', 'DME', '2026-03-06 13:20:00+03:00', '2026-03-06 14:55:00+03:00', 170, 149, 455000, 'SCHEDULED'),
    ('S7 Airlines','S71011', 'VKO', 'LED', '2026-03-08 07:45:00+03:00', '2026-03-08 09:20:00+03:00', 170, 0, 430000, 'COMPLETED'),
    ('S7 Airlines','S71011', 'SLY', 'DME', '2026-03-10 06:00:00+05:00', '2026-03-10 07:35:00+03:00', 170, 170, 890000, 'CANCELLED'),
    ('S7 Airlines','S71011', 'DME', 'SLY', '2026-03-12 15:50:00+03:00', '2026-03-12 21:25:00+05:00', 170, 3, 905000, 'DEPARTED')
ON CONFLICT (flight_num, departure_time) DO NOTHING;
