"""
Prometheus-style metrics collection and exposition.
"""
from collections import defaultdict
from typing import Dict, List, Tuple
import threading


class MetricsCollector:
    """Thread-safe metrics collector for Prometheus-style metrics."""
    
    def __init__(self):
        self._lock = threading.Lock()
        # Counter: {metric_name: {labels_tuple: count}}
        self._counters: Dict[str, Dict[Tuple[str, ...], int]] = defaultdict(lambda: defaultdict(int))
        # Histogram buckets for latency
        self._histogram_buckets: Dict[str, Dict[Tuple[str, ...], Dict[str, int]]] = defaultdict(
            lambda: defaultdict(lambda: defaultdict(int))
        )
        self._histogram_sum: Dict[str, Dict[Tuple[str, ...], float]] = defaultdict(
            lambda: defaultdict(float)
        )
        self._histogram_count: Dict[str, Dict[Tuple[str, ...], int]] = defaultdict(
            lambda: defaultdict(int)
        )
        
        # Define histogram buckets for latency (in ms)
        self._latency_buckets = [10, 25, 50, 100, 250, 500, 1000, 2500, 5000, float('inf')]
    
    def inc_counter(self, name: str, labels: Dict[str, str], value: int = 1):
        """Increment a counter metric."""
        labels_tuple = tuple(sorted(labels.items()))
        with self._lock:
            self._counters[name][labels_tuple] += value
    
    def observe_histogram(self, name: str, labels: Dict[str, str], value: float):
        """Observe a value for a histogram metric."""
        labels_tuple = tuple(sorted(labels.items()))
        with self._lock:
            # Update sum and count
            self._histogram_sum[name][labels_tuple] += value
            self._histogram_count[name][labels_tuple] += 1
            
            # Update buckets
            for bucket in self._latency_buckets:
                bucket_key = str(bucket) if bucket != float('inf') else "+Inf"
                if value <= bucket:
                    self._histogram_buckets[name][labels_tuple][bucket_key] += 1
    
    def _format_labels(self, labels_tuple: Tuple[Tuple[str, str], ...]) -> str:
        """Format labels as Prometheus label string."""
        if not labels_tuple:
            return ""
        parts = [f'{k}="{v}"' for k, v in labels_tuple]
        return "{" + ",".join(parts) + "}"
    
    def export(self) -> str:
        """Export all metrics in Prometheus text format."""
        lines = []
        
        with self._lock:
            # Export counters
            for metric_name, label_values in self._counters.items():
                lines.append(f"# HELP {metric_name} Counter metric")
                lines.append(f"# TYPE {metric_name} counter")
                for labels_tuple, count in sorted(label_values.items()):
                    labels_str = self._format_labels(labels_tuple)
                    lines.append(f"{metric_name}{labels_str} {count}")
            
            # Export histograms
            for metric_name, label_buckets in self._histogram_buckets.items():
                lines.append(f"# HELP {metric_name} Histogram metric")
                lines.append(f"# TYPE {metric_name} histogram")
                
                for labels_tuple, buckets in sorted(label_buckets.items()):
                    labels_base = dict(labels_tuple)
                    
                    # Export bucket counts (cumulative)
                    cumulative = 0
                    for bucket in self._latency_buckets:
                        bucket_key = str(bucket) if bucket != float('inf') else "+Inf"
                        cumulative += buckets.get(bucket_key, 0)
                        bucket_labels = labels_base.copy()
                        bucket_labels["le"] = bucket_key
                        labels_str = self._format_labels(tuple(sorted(bucket_labels.items())))
                        lines.append(f"{metric_name}_bucket{labels_str} {cumulative}")
                    
                    # Export sum and count
                    labels_str = self._format_labels(labels_tuple)
                    sum_value = self._histogram_sum[metric_name][labels_tuple]
                    count_value = self._histogram_count[metric_name][labels_tuple]
                    lines.append(f"{metric_name}_sum{labels_str} {sum_value:.2f}")
                    lines.append(f"{metric_name}_count{labels_str} {count_value}")
        
        return "\n".join(lines) + "\n"


# Global metrics collector instance
metrics = MetricsCollector()


def record_http_request(path: str, status: int, latency_ms: float):
    """Record an HTTP request metric."""
    metrics.inc_counter("http_requests_total", {"path": path, "status": str(status)})
    metrics.observe_histogram("request_latency_ms", {"path": path}, latency_ms)


def record_webhook_result(result: str):
    """Record a webhook processing outcome."""
    metrics.inc_counter("webhook_requests_total", {"result": result})
