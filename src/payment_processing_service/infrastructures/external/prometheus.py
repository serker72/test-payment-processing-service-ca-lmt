from prometheus_client import Counter, Gauge, Histogram
from prometheus_fastapi_instrumentator import Instrumentator

# Бизнес-метрики
PAYMENTS_TOTAL = Counter(
    "payments_total",
    "Total number of payments",
    ["currency", "status"],
)

PAYMENT_AMOUNT = Histogram(
    "payment_amount",
    "payment amount",
    ["currency"],
    buckets=[100, 500, 1000, 5000, 10000, 50000, 100000, 500000, 1000000],
)

ACTIVE_USERS = Gauge(
    "active_users",
    "Number of currently active users",
)

# Метрики внешних зависимостей
DB_QUERY_DURATION = Histogram(
    "db_query_duration_seconds",
    "Database query duration",
    ["query_type", "table"],
    buckets=[0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
)

EXTERNAL_API_REQUESTS = Counter(
    "external_api_requests_total",
    "External API requests",
    ["service", "method", "status"],
)

# 1. Latency — время обработки запросов
REQUEST_LATENCY = Histogram(
    "http_request_latency_seconds",
    "Time spent processing a request",
    ["method", "endpoint", "status_code"],
    buckets=(0.01, 0.05, 0.1, 0.5, 1, 2.5, 5, 10, 20, 30, 40, 50, 60),
)

# 2. Traffic — объём запросов
REQUEST_COUNTER = Counter(
    "http_requests_total",
    "Total number of requests",
    ["method", "endpoint", "status_code"],
)

# 3. Errors — количество ошибок
REQUEST_ERRORS = Counter(
    "http_errors_total",
    "Total number of errors",
    ["method", "endpoint", "status_code", "error_type"],
)

# 4. Saturation — насколько загружен сервис
IN_FLIGHT = Gauge(
    "http_requests_in_flight",
    "Number of concurrent requests",
)

# Датчик глубины очереди задач
QUEUE_DEPTH = Gauge(
    name="work_queue_depth",
    documentation="Backlog of tasks in the queue",
)

DB_POOL_USAGE = Gauge(
    "db_connection_pool_usage_ratio",
    "Database connection pool usage (0-1)",
)


def setup_prometheus(app):
    """Инициализация Prometheus."""
    Instrumentator().instrument(app).expose(app)
