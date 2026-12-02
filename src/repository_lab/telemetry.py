import logging
import os
from importlib.metadata import PackageNotFoundError, version

from fastapi import FastAPI
from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import (
    OTLPMetricExporter,
)
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

_providers: list = []
_handler: LoggingHandler | None = None
# uvicorn.access does not propagate to the root logger, so it needs its own handler
_LOGGER_NAMES = ("", "uvicorn.access")


def _service_version() -> str:
    try:
        return version("repository-lab")
    except PackageNotFoundError:
        return "unknown"


def setup_telemetry(app: FastAPI) -> bool:
    global _handler
    if not os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return False

    # service.name comes from OTEL_SERVICE_NAME,
    # endpoint from OTEL_EXPORTER_OTLP_ENDPOINT
    resource = Resource.create({"service.version": _service_version()})

    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(tracer_provider)

    meter_provider = MeterProvider(
        resource=resource,
        metric_readers=[
            PeriodicExportingMetricReader(
                OTLPMetricExporter(), export_interval_millis=10000
            )
        ],
    )
    metrics.set_meter_provider(meter_provider)

    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
    set_logger_provider(logger_provider)

    _handler = LoggingHandler(level=logging.INFO, logger_provider=logger_provider)
    logging.getLogger().setLevel(logging.INFO)
    for name in _LOGGER_NAMES:
        logging.getLogger(name).addHandler(_handler)

    _providers.extend([tracer_provider, meter_provider, logger_provider])

    # Providers must exist before instrumenting; SQLAlchemy before the engine is created
    FastAPIInstrumentor.instrument_app(app)
    if not SQLAlchemyInstrumentor().is_instrumented_by_opentelemetry:
        SQLAlchemyInstrumentor().instrument()
    return True


def shutdown_telemetry() -> None:
    global _handler
    if _handler is not None:
        for name in _LOGGER_NAMES:
            logging.getLogger(name).removeHandler(_handler)
        _handler = None
    while _providers:
        _providers.pop().shutdown()
