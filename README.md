# HSE SOA HW-3
## Мозгин Н.С. БКНАД-232

Реализация домашнего задания `Flight Booking: gRPC + Redis` до 8 баллов.

Архитектура:

```
Client (REST) → Booking Service → (gRPC) → Flight Service
                      ↓                          ↓
                 PostgreSQL               PostgreSQL + Redis
```

Схема БД:

![](<./docs/db/schema.png>)

Запуск:

```bash
docker compose up --build
```
