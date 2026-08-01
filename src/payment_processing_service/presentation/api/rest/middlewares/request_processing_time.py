import time
from uuid import uuid4

import structlog
from fastapi import Request
from opentelemetry import trace
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from payment_processing_service.infrastructures.external.prometheus import (
    IN_FLIGHT,
    REQUEST_COUNTER,
    REQUEST_ERRORS,
    REQUEST_LATENCY,
)
from payment_processing_service.presentation.utils.helpers.request import (
    get_client_ip_from_request,
    get_client_user_agent_from_request,
)

logger = structlog.stdlib.get_logger()


class RequestProcessingTimeMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, header_name: str = "X-Process-Time"):
        super().__init__(app)
        self.header_name = header_name

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start_time = time.perf_counter()

        request_id = request.headers.get("x-request-id") or uuid4().hex
        user_ip = get_client_ip_from_request(request)
        user_agent = get_client_user_agent_from_request(request)
        idempotency_key = request.headers.get("Idempotency-Key")

        # Привязываем контекст — все логи внутри запроса получат эти поля
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            client_ip=user_ip,
            client_user_agent=user_agent,
        )

        # Добавляем exemplar с trace_id
        span = trace.get_current_span()
        exemplar = {}
        if span and span.is_recording():
            ctx = span.get_span_context()
            exemplar = {"trace_id": format(ctx.trace_id, "032x")}

        # IN_FLIGHT.set(IN_FLIGHT.get() + 1 if "IN_FLIGHT" in globals() else 1)
        IN_FLIGHT.inc()

        try:
            request.state.request_id = request_id
            request.state.idempotency_key = idempotency_key
            response = await call_next(request)
            duration_ms = (time.perf_counter() - start_time) * 1000

            await logger.ainfo(
                "request_completed",
                status_code=response.status_code,
                duration_ms=round(duration_ms, 2),
            )
            response.headers["X-Request-ID"] = request_id
            response.headers[self.header_name] = "{0:.2f}".format(duration_ms)

            REQUEST_LATENCY.labels(
                method=request.method, endpoint=request.url.path, status_code=response.status_code
            ).observe(duration_ms, exemplar=exemplar)

            REQUEST_COUNTER.labels(
                method=request.method, endpoint=request.url.path, status_code=response.status_code
            ).inc(exemplar=exemplar)

            error_type = (response.status_code // 100) * 100
            if error_type >= 400:
                REQUEST_ERRORS.labels(
                    method=request.method, endpoint=request.url.path, status_code=500, error_type=error_type
                ).inc(exemplar=exemplar)

            return response
        except Exception as exc:
            duration_ms = (time.perf_counter() - start_time) * 1000
            await logger.aerror(
                "request_failed",
                error=str(exc),
                error_type=type(exc).__name__,
                duration_ms=round(duration_ms, 2),
            )

            REQUEST_LATENCY.labels(method=request.method, endpoint=request.url.path, status_code=500).observe(
                duration_ms, exemplar=exemplar
            )
            REQUEST_COUNTER.labels(method=request.method, endpoint=request.url.path, status_code=500).inc(
                exemplar=exemplar
            )
            REQUEST_ERRORS.labels(
                method=request.method, endpoint=request.url.path, status_code=500, error_type=500
            ).inc(exemplar=exemplar)

            raise
