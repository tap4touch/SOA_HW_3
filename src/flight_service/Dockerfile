FROM python:3.13-slim AS builder
WORKDIR /app
ENV PYTHONUNBUFFERED=1

COPY src/flight_service/requirements.txt requirements.txt
RUN pip install --no-cache-dir \
    --trusted-host pypi.org \
    --trusted-host pypi.python.org \
    --trusted-host files.pythonhosted.org \
    -r requirements.txt

COPY src/flight_service/ ./
COPY docs/proto/ proto/

RUN mkdir -p app/gen/flight_service/v1 && \
    python -m grpc_tools.protoc \
      -I proto \
      --python_out=app/gen \
      --grpc_python_out=app/gen \
      proto/flight_service/v1/flight_service.proto && \
    touch app/gen/__init__.py app/gen/flight_service/__init__.py app/gen/flight_service/v1/__init__.py && \
    sed -i 's/from flight_service\.v1 import/from app.gen.flight_service.v1 import/g' \
      app/gen/flight_service/v1/flight_service_pb2_grpc.py

FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1

COPY --from=builder /usr/local /usr/local
COPY --from=builder /app /app

EXPOSE 50051
CMD ["python", "-m", "app.main"]
