from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


def setup_telemetry(
    app: FastAPI, project_info: dict, project_environment: str, collector_host: str, collector_port: int
):
    """Инициализация OpenTelemetry с экспортом в OTLP (Jaeger/Tempo)."""
    resource = Resource(
        attributes={
            "service.name": project_info["name"],
            "service.version": project_info["version"],
            "deployment.environment": project_environment,
        }
    )

    # TracerProvider — центральный объект для создания трейсов
    provider = TracerProvider(resource=resource)

    # Экспорт через OTLP (gRPC) — универсальный протокол
    otlp_exporter = OTLPSpanExporter(
        endpoint=f"http://{collector_host}:{collector_port}/v1/traces",  # или Tempo, или OTel Collector
    )

    # BatchSpanProcessor — буферизация и отправка пачками
    provider.add_span_processor(
        BatchSpanProcessor(
            otlp_exporter,
            max_queue_size=2048,
            max_export_batch_size=512,
            schedule_delay_millis=5000,
        )
    )

    trace.set_tracer_provider(provider)

    FastAPIInstrumentor.instrument_app(app)
    HTTPXClientInstrumentor().instrument()
    SQLAlchemyInstrumentor().instrument()
    RedisInstrumentor().instrument()
