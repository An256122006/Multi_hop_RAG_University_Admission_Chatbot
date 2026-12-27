"""OpenTelemetry + Arize Phoenix tracing instrumentation (non-blocking if collector offline)."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Iterator

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

logger = logging.getLogger(__name__)

_INITIALIZED = False


def init_telemetry(service_name: str, enabled: bool, collector_endpoint: str) -> None:
    global _INITIALIZED
    if _INITIALIZED:
        return
    _INITIALIZED = True

    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)

    if enabled and collector_endpoint:
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            exporter = OTLPSpanExporter(endpoint=collector_endpoint, timeout=3)
            provider.add_span_processor(BatchSpanProcessor(exporter))
            logger.info("OpenTelemetry/Phoenix exporter configured: %s", collector_endpoint)
        except Exception as exc:  # pragma: no cover
            logger.warning("Failed to configure OTLP exporter (%s); using noop tracing.", exc)

    trace.set_tracer_provider(provider)


def get_tracer(name: str = "ptit_rag"):
    return trace.get_tracer(name)


@contextmanager
def traced_span(name: str, attributes: dict[str, Any] | None = None) -> Iterator[Any]:
    tracer = get_tracer()
    with tracer.start_as_current_span(name) as span:
        if attributes:
            for k, v in attributes.items():
                if v is not None:
                    span.set_attribute(k, str(v) if not isinstance(v, (bool, int, float, str)) else v)
        yield span
