import threading
from collections import defaultdict
from dataclasses import dataclass, field


@dataclass
class _CounterSeries:
    values: dict[tuple[tuple[str, str], ...], float] = field(
        default_factory=lambda: defaultdict(float)
    )


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "")


class MetricsRegistry:
    """Thread-safe in-memory Prometheus & operational metrics collector without external SaaS."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, _CounterSeries] = defaultdict(_CounterSeries)

    def inc(
        self,
        name: str,
        value: float = 1.0,
        **labels: str,
    ) -> None:
        key = tuple(sorted((str(k), str(v)) for k, v in labels.items()))
        with self._lock:
            self._counters[name].values[key] += value

    def record_http_request(
        self, *, method: str, route: str, status_code: int, duration_ms: float
    ) -> None:
        status_class = f"{status_code // 100}xx"
        self.inc(
            "gitlee_http_requests_total",
            1.0,
            method=method.upper(),
            route=route,
            status_class=status_class,
        )
        self.inc(
            "gitlee_http_request_duration_ms_sum",
            max(0.0, duration_ms),
            method=method.upper(),
            route=route,
        )
        self.inc(
            "gitlee_http_request_duration_ms_count",
            1.0,
            method=method.upper(),
            route=route,
        )

    def record_cache_op(self, *, op: str, outcome: str) -> None:
        self.inc("gitlee_cache_operations_total", 1.0, op=op, outcome=outcome)

    def record_provider_request(self, *, provider: str, outcome: str, duration_ms: float) -> None:
        self.inc("gitlee_provider_requests_total", 1.0, provider=provider, outcome=outcome)
        self.inc(
            "gitlee_provider_request_duration_ms_sum",
            max(0.0, duration_ms),
            provider=provider,
        )
        self.inc("gitlee_provider_request_duration_ms_count", 1.0, provider=provider)

    def record_celery_task(
        self, *, task: str, outcome: str, duration_ms: float | None = None
    ) -> None:
        self.inc("gitlee_celery_tasks_total", 1.0, task=task, outcome=outcome)
        if duration_ms is not None:
            self.inc("gitlee_celery_task_duration_ms_sum", max(0.0, duration_ms), task=task)
            self.inc("gitlee_celery_task_duration_ms_count", 1.0, task=task)

    def record_ai_call(
        self,
        *,
        provider: str,
        outcome: str,
        duration_ms: float,
        total_tokens: int | None = None,
    ) -> None:
        self.inc("gitlee_ai_requests_total", 1.0, provider=provider, outcome=outcome)
        self.inc("gitlee_ai_request_duration_ms_sum", max(0.0, duration_ms), provider=provider)
        self.inc("gitlee_ai_request_duration_ms_count", 1.0, provider=provider)
        if total_tokens is not None and total_tokens > 0:
            self.inc("gitlee_ai_tokens_total", float(total_tokens), provider=provider)

    def snapshot(self) -> dict[str, list[dict[str, object]]]:
        with self._lock:
            out: dict[str, list[dict[str, object]]] = {}
            for name, series in sorted(self._counters.items()):
                items: list[dict[str, object]] = []
                for label_tuple, val in sorted(series.values.items()):
                    items.append({"labels": dict(label_tuple), "value": round(val, 4)})
                out[name] = items
            return out

    def render_prometheus(self, *, gauges: dict[str, float] | None = None) -> str:
        lines: list[str] = []
        with self._lock:
            for name, series in sorted(self._counters.items()):
                lines.append(f"# TYPE {name} counter")
                for label_tuple, val in sorted(series.values.items()):
                    if label_tuple:
                        label_str = ",".join(
                            f'{k}="{_escape_label(v)}"' for k, v in label_tuple
                        )
                        lines.append(f"{name}{{{label_str}}} {val:.4f}".rstrip("0").rstrip("."))
                    else:
                        lines.append(f"{name} {val:.4f}".rstrip("0").rstrip("."))
        if gauges:
            for g_name, g_val in sorted(gauges.items()):
                lines.append(f"# TYPE {g_name} gauge")
                lines.append(f"{g_name} {g_val:.4f}".rstrip("0").rstrip("."))
        return "\n".join(lines) + ("\n" if lines else "")

    def reset(self) -> None:
        """Clear collected in-memory metrics (intended for unit tests)."""
        with self._lock:
            self._counters.clear()


metrics_registry = MetricsRegistry()
