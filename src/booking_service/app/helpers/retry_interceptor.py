"""
gRPC client-side retry interceptor with exponential backoff.

Retries only on transient transport errors allowed by the homework:
UNAVAILABLE and DEADLINE_EXCEEDED.
"""

import time
from typing import Callable

import grpc


_RETRYABLE_CODES = {
    grpc.StatusCode.UNAVAILABLE,
    grpc.StatusCode.DEADLINE_EXCEEDED,
}


class RetryInterceptor(grpc.UnaryUnaryClientInterceptor):
    def __init__(self, max_attempts: int = 3, base_delay: float = 0.1, multiplier: float = 2.0):
        self._max_attempts = max_attempts
        self._base_delay = base_delay
        self._multiplier = multiplier

    def intercept_unary_unary(  # type: ignore[override]
        self,
        continuation: Callable,
        client_call_details: grpc.ClientCallDetails,
        request,
    ):
        last_error = None
        delay = self._base_delay

        for attempt in range(1, self._max_attempts + 1):
            response = continuation(client_call_details, request)

            try:
                result = response.result()
                if attempt > 1:
                    print(
                        f"[RetryInterceptor] {client_call_details.method} succeeded on attempt {attempt}",
                        flush=True,
                    )
                return _FakeResponse(result)
            except grpc.RpcError as error:
                last_error = error
                code = error.code()
                if code not in _RETRYABLE_CODES or attempt == self._max_attempts:
                    break

                print(
                    f"[RetryInterceptor] {client_call_details.method} failed "
                    f"(attempt {attempt}/{self._max_attempts}, code={code.name}) "
                    f"retrying in {delay:.1f}s",
                    flush=True,
                )
                time.sleep(delay)
                delay *= self._multiplier

        return _FakeFailResponse(last_error)  # type: ignore[arg-type]


class _FakeResponse:
    def __init__(self, value):
        self._value = value

    def result(self):
        return self._value

    def __iter__(self):
        return iter([self._value])


class _FakeFailResponse:
    def __init__(self, error: grpc.RpcError):
        self._error = error

    def result(self):
        raise self._error

    def __iter__(self):
        raise self._error
