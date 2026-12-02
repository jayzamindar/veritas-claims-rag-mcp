"""OpenTelemetry tracing and metrics instrumentation with deterministic shutdown."""

from __future__ import annotations

import threading
import time
from collections.abc import AsyncIterator, Iterator, Mapping
from contextlib import asynccontextmanager, contextmanager

from opentelemetry import metrics, trace
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import Status, StatusCode

AttributeValue = str | int | float | bool


class ObservabilityManager:
    """Manages OpenTelemetry TracerProvider, MeterProvider, and critical operation metrics."""

    def __init__(self, service_name: str = "veritas-claims-rag-mcp") -> None:
        resource = Resource.create({"service.name": service_name})
        self.span_exporter = InMemorySpanExporter()
        self.tracer_provider = TracerProvider(resource=resource)
        self.tracer_provider.add_span_processor(SimpleSpanProcessor(self.span_exporter))

        self.metric_reader = InMemoryMetricReader()
        self.meter_provider = MeterProvider(
            resource=resource,
            metric_readers=[self.metric_reader],
        )

        self._tracer = self.tracer_provider.get_tracer(service_name)
        self._meter = self.meter_provider.get_meter(service_name)
        self._operation_counter = self._meter.create_counter(
            name="veritas.operation.count",
            description="Total count of instrumented Veritas Claims operations",
        )
        self._error_counter = self._meter.create_counter(
            name="veritas.operation.errors",
            description="Total count of failed Veritas Claims operations",
        )
        self._latency_histogram = self._meter.create_histogram(
            name="veritas.operation.duration_ms",
            unit="ms",
            description="Duration of instrumented Veritas Claims operations in milliseconds",
        )
        self._adjudication_counter = self._meter.create_counter(
            name="veritas.adjudication.count",
            description="Total claims adjudications grouped by tier, action, and engine",
        )
        self._shutdown_lock = threading.Lock()
        self._is_shutdown = False

    def register_as_global(self) -> None:
        """Register this manager's providers as the global OpenTelemetry providers."""
        trace.set_tracer_provider(self.tracer_provider)
        metrics.set_meter_provider(self.meter_provider)

    @contextmanager
    def trace_span(
        self,
        name: str,
        attributes: Mapping[str, AttributeValue] | None = None,
    ) -> Iterator[trace.Span]:
        """Execute a synchronous operation inside an OpenTelemetry span with latency metrics."""
        start = time.perf_counter()
        attrs: dict[str, AttributeValue] = dict(attributes) if attributes else {}
        with self._tracer.start_as_current_span(name, attributes=attrs) as span:
            try:
                yield span
            except Exception as exc:
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                self._error_counter.add(1, {"operation": name})
                raise
            finally:
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                self._operation_counter.add(1, {"operation": name})
                self._latency_histogram.record(elapsed_ms, {"operation": name})

    @asynccontextmanager
    async def async_trace_span(
        self,
        name: str,
        attributes: Mapping[str, AttributeValue] | None = None,
    ) -> AsyncIterator[trace.Span]:
        """Execute an async operation inside an OpenTelemetry span with latency metrics."""
        start = time.perf_counter()
        attrs: dict[str, AttributeValue] = dict(attributes) if attributes else {}
        with self._tracer.start_as_current_span(name, attributes=attrs) as span:
            try:
                yield span
            except Exception as exc:
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                self._error_counter.add(1, {"operation": name})
                raise
            finally:
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                self._operation_counter.add(1, {"operation": name})
                self._latency_histogram.record(elapsed_ms, {"operation": name})

    def record_adjudication_telemetry(
        self,
        action_type: str,
        tier: str,
        engine_used: str,
        quarantined: bool,
        duration_ms: float,
    ) -> None:
        """Record claims adjudication counter and latency telemetry."""
        labels: dict[str, AttributeValue] = {
            "action_type": action_type,
            "tier": tier,
            "engine_used": engine_used,
            "quarantined": quarantined,
        }
        self._adjudication_counter.add(1, labels)
        self._latency_histogram.record(duration_ms, {"operation": "adjudicate"})

    def shutdown(self) -> None:
        """Flush and cleanly shut down TracerProvider and MeterProvider."""
        with self._shutdown_lock:
            if self._is_shutdown:
                return
            self.tracer_provider.shutdown()
            self.meter_provider.shutdown()
            self._is_shutdown = True


_MANAGER_LOCK = threading.Lock()
_DEFAULT_MANAGER: ObservabilityManager | None = None


def get_observability_manager() -> ObservabilityManager:
    """Return the singleton ObservabilityManager, creating it if needed."""
    global _DEFAULT_MANAGER
    with _MANAGER_LOCK:
        if _DEFAULT_MANAGER is None or _DEFAULT_MANAGER._is_shutdown:
            _DEFAULT_MANAGER = ObservabilityManager()
        return _DEFAULT_MANAGER


@contextmanager
def trace_span(
    name: str,
    attributes: Mapping[str, AttributeValue] | None = None,
) -> Iterator[trace.Span]:
    """Convenience module-level sync trace_span context manager."""
    with get_observability_manager().trace_span(name, attributes=attributes) as span:
        yield span


@asynccontextmanager
async def async_trace_span(
    name: str,
    attributes: Mapping[str, AttributeValue] | None = None,
) -> AsyncIterator[trace.Span]:
    """Convenience module-level async trace_span context manager."""
    async with get_observability_manager().async_trace_span(name, attributes=attributes) as span:
        yield span


def shutdown_observability() -> None:
    """Shut down the global ObservabilityManager TracerProvider and MeterProvider."""
    global _DEFAULT_MANAGER
    with _MANAGER_LOCK:
        if _DEFAULT_MANAGER is not None:
            _DEFAULT_MANAGER.shutdown()
            _DEFAULT_MANAGER = None
