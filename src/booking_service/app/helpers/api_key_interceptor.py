import grpc


class _ClientCallDetails(grpc.ClientCallDetails):
    def __init__(
        self,
        method,
        timeout,
        metadata,
        credentials,
        wait_for_ready,
        compression,
    ) -> None:
        self.method = method
        self.timeout = timeout
        self.metadata = metadata
        self.credentials = credentials
        self.wait_for_ready = wait_for_ready
        self.compression = compression


class ApiKeyClientInterceptor(grpc.UnaryUnaryClientInterceptor):
    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def intercept_unary_unary(self, continuation, client_call_details, request):  # type: ignore[override]
        metadata = list(client_call_details.metadata or [])
        metadata.append(("x-api-key", self._api_key))

        updated_details = _ClientCallDetails(
            method=client_call_details.method,
            timeout=client_call_details.timeout,
            metadata=tuple(metadata),
            credentials=client_call_details.credentials,
            wait_for_ready=getattr(client_call_details, "wait_for_ready", None),
            compression=getattr(client_call_details, "compression", None),
        )
        return continuation(updated_details, request)
