from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from repository_lab import telemetry
from repository_lab.database import Base, get_session
from repository_lab.main import app


def test_setup_is_disabled_without_endpoint(monkeypatch):
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    assert telemetry.setup_telemetry(FastAPI()) is False


def test_setup_enabled_with_endpoint(monkeypatch):
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_TIMEOUT", "1")
    try:
        assert telemetry.setup_telemetry(FastAPI()) is True
    finally:
        telemetry.shutdown_telemetry()


def test_instrumented_router_handles_requests(monkeypatch):
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_TIMEOUT", "1")
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    def override_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    telemetry.setup_telemetry(app)
    try:
        client = TestClient(app)
        response = client.get("/items/999999")
        assert response.status_code == 404
    finally:
        FastAPIInstrumentor.uninstrument_app(app)
        telemetry.shutdown_telemetry()
        app.dependency_overrides.clear()
        engine.dispose()
