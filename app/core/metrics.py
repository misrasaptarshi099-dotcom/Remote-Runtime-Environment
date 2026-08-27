"""Prometheus metrics instrumentation for submissions, execution latency, and worker health."""

from prometheus_client import Counter, Gauge, Histogram

# Submission counters
SUBMISSIONS_TOTAL = Counter(
    "rre_submissions_total",
    "Total count of submissions admitted by the API",
    ["language", "status"],
)

SUBMISSION_VERDICTS_TOTAL = Counter(
    "rre_submission_verdicts_total",
    "Final verdicts evaluated for submissions",
    ["language", "verdict"],
)

# Queue gauges
QUEUE_DEPTH = Gauge(
    "rre_queue_depth",
    "Number of pending submissions waiting in Redis Streams queue",
)

ACTIVE_WORKERS = Gauge(
    "rre_active_workers",
    "Number of worker processes currently running",
)

ACTIVE_EXECUTIONS = Gauge(
    "rre_active_executions",
    "Number of sandbox containers actively executing submissions",
)

# Latency & resource histograms
EXECUTION_DURATION_SECONDS = Histogram(
    "rre_execution_duration_seconds",
    "Wall-clock execution duration of participant sandbox containers",
    ["language"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0),
)

QUEUE_WAIT_SECONDS = Histogram(
    "rre_queue_wait_seconds",
    "Duration submissions spend in Redis queue before worker pickup",
    buckets=(0.01, 0.05, 0.1, 0.5, 1.0, 5.0, 15.0, 30.0),
)

CPU_TIME_MS = Histogram(
    "rre_cpu_time_ms",
    "Measured CPU time in milliseconds for participant code execution",
    ["language"],
    buckets=(10, 50, 100, 250, 500, 1000, 2000, 5000),
)

PEAK_MEMORY_KB = Histogram(
    "rre_peak_memory_kb",
    "Peak resident set size memory in kilobytes consumed by execution",
    ["language"],
    buckets=(4096, 16384, 65536, 131072, 262144, 524288),
)
