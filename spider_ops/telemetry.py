"""Explicit OTLP/HTTP metric export to a local collector."""

import re

from .monitor import FIELDS


class Telemetry:
    def __init__(self, endpoint):
        match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/v1/metrics", endpoint)
        if not match or int(match[1]) > 65535:
            raise ValueError("expected a loopback collector")
        import requests
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import (
            OTLPMetricExporter,
        )
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import InMemoryMetricReader
        from opentelemetry.sdk.resources import Resource

        class DirectSession(requests.Session):
            def request(self, *args, **kwargs):
                kwargs["allow_redirects"] = False
                response = super().request(*args, **kwargs)
                if response.is_redirect:
                    raise requests.RequestException("collector redirect refused")
                return response

        session = DirectSession()
        session.trust_env = False
        self.exporter = OTLPMetricExporter(
            endpoint=endpoint, session=session, timeout=2, headers={"Content-Type": "application/x-protobuf"}
        )
        self.reader = InMemoryMetricReader()
        self.provider = MeterProvider(
            resource=Resource({"service.name": "blood-spider"}),
            metric_readers=[self.reader],
            shutdown_on_exit=False,
        )
        meter = self.provider.get_meter("blood_spider")
        self.gauges = {
            key: meter.create_gauge("blood_spider_" + key, description=description)
            for key, description in FIELDS.items()
        }

    def emit(self, values):
        from opentelemetry.sdk.metrics.export import MetricExportResult

        for key, gauge in self.gauges.items():
            gauge.set(values[key])
        result = self.exporter.export(self.reader.get_metrics_data(), timeout_millis=2000)
        if result != MetricExportResult.SUCCESS:
            raise RuntimeError("metrics export failed")

    def close(self):
        self.provider.shutdown()
        self.exporter.shutdown()
