"""OTLP traces/metrics and trace-correlated stdout logs, collected by OTel agent."""

import json
import logging
import os
import time
from pathlib import Path

from flask import g, request
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from opentelemetry.instrumentation.requests import RequestsInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.metrics.view import ExplicitBucketHistogramAggregation, View
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


class JSONFormatter(logging.Formatter):
    def format(self, record):
        sc = trace.get_current_span().get_span_context()
        return json.dumps(
            {
                "service_name": os.getenv("OTEL_SERVICE_NAME", "unknown"),
                "level": record.levelname,
                "message": record.getMessage(),
                "trace_id": format(sc.trace_id, "032x") if sc.is_valid else "",
            }
        )


def setup(app):
    if not os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return
    res = Resource.create({"service.name": os.environ["OTEL_SERVICE_NAME"]})
    provider = TracerProvider(resource=res)
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    metrics.set_meter_provider(
        MeterProvider(
            resource=res,
            views=[
                View(
                    instrument_name="app.http.duration",
                    aggregation=ExplicitBucketHistogramAggregation(
                        boundaries=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10]
                    ),
                )
            ],
            metric_readers=[
                PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=5000)
            ],
        )
    )
    FlaskInstrumentor().instrument_app(app, excluded_urls=".*/health")
    RequestsInstrumentor().instrument()
    for handler in logging.getLogger().handlers:
        handler.setFormatter(JSONFormatter())
    meter = metrics.get_meter(os.environ["OTEL_SERVICE_NAME"])
    count = meter.create_counter("app.http.requests")
    duration = meter.create_histogram("app.http.duration", unit="s")

    @app.before_request
    def begin():
        g.started = time.monotonic()
        # Local-only fault injection. The container marker vanishes on pod replacement.
        if (
            os.getenv("ENABLE_FAULT_INJECTION") == "true"
            and request.path != "/health"
            and Path("/tmp/inject-failure").exists()  # nosec B108 -- local fault marker, no secret or file write
        ):
            return {"error": "controlled failure for incident demonstration"}, 500

    @app.after_request
    def end(response):
        sc = trace.get_current_span().get_span_context()
        response.headers["X-Trace-ID"] = format(sc.trace_id, "032x")
        if request.path != "/health":
            attrs = {
                "service_name": os.environ["OTEL_SERVICE_NAME"],
                "status_code": str(response.status_code),
            }
            count.add(1, attrs)
            duration.record(time.monotonic() - g.started, attrs)
            logging.info("%s %s status=%s", request.method, request.path, response.status_code)
        return response
