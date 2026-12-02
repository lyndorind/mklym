from fastapi import FastAPI

from repository_lab import telemetry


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
