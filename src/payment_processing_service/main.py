from contextlib import asynccontextmanager

import structlog
from circuit_breaker import CircuitBreakerInputDto, CircuitBreakerMiddleware
from dishka import AsyncContainer, make_async_container
from dishka.integrations.fastapi import FastapiProvider, setup_dishka
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from payment_processing_service.config.log import setup_logging
from payment_processing_service.config.settings import Settings
from payment_processing_service.infrastructures.external.opentelemetry import setup_telemetry
from payment_processing_service.infrastructures.external.prometheus import setup_prometheus
from payment_processing_service.infrastructures.ioc.di import get_providers
from payment_processing_service.presentation.api.rest.error_handling import setup_exception_handlers
from payment_processing_service.presentation.api.rest.middlewares.api_key_header import ApiKeyHeaderMiddleware
from payment_processing_service.presentation.api.rest.middlewares.request_processing_time import (
    RequestProcessingTimeMiddleware,
)
from payment_processing_service.presentation.api.rest.v1.routers import api_v1_router
from payment_processing_service.presentation.utils.helpers.custom_json import CustomJSONResponse
from payment_processing_service.presentation.utils.helpers.project import get_project_info

without_authentication_endpoints = [
    "/",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/metrics",
    "/api/v1/healthcheck",
    "/api/v1/webhooks",
]

container: AsyncContainer = make_async_container(*(get_providers() + [FastapiProvider()]))
settings: Settings = container.get_sync(Settings)
log_level = "DEBUG" if settings.app.backend_debug is True else "INFO"
logger = structlog.stdlib.get_logger()
project_info = get_project_info()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    setup_logging(json_logs=True, log_level=log_level)
    setup_telemetry(
        app=_app,
        project_info=project_info,
        project_environment=settings.app.project_environment,
        collector_host=settings.open_telemetry.collector_host,
        collector_port=settings.open_telemetry.collector_port,
    )
    yield


app = FastAPI(
    title=project_info["description"],
    version=project_info["version"],
    default_response_class=CustomJSONResponse,
    lifespan=lifespan,
)

app.add_middleware(RequestProcessingTimeMiddleware)
app.add_middleware(
    CORSMiddleware,  # type: ignore[arg-type]
    allow_origins=settings.cors.cors_origins,
    allow_credentials=settings.cors.cors_allow_credentials,
    allow_methods=settings.cors.cors_allow_methods,
    allow_headers=settings.cors.cors_allow_headers,
)
app.add_middleware(
    ApiKeyHeaderMiddleware,  # type: ignore[arg-type]
    key_value=settings.app.backend_authentication_header_value,
    header_name=settings.app.backend_authentication_header_key,
    ignored_endpoints=without_authentication_endpoints,
)
# app.add_middleware(
#     CircuitBreakerMiddleware,
#     circuit_breaker_input=CircuitBreakerInputDto(
#         exception_list=(Exception,),
#         half_open_retry_count=settings.circuit_breaker.circuit_breaker_half_open_retry_count,
#         half_open_retry_timeout_seconds=settings.circuit_breaker.circuit_breaker_half_open_retry_timeout_seconds,
#     ),
# )

setup_dishka(container, app)

setup_exception_handlers(app)
app.include_router(api_v1_router, prefix="/api")

setup_prometheus(app)
