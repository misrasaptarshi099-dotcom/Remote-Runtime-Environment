# Architecture — Remote Runtime Environment (RRE)

## 1. Architecture Principles

1. **Untrusted code never executes in the API process.**
2. **The database is the source of truth for durable submission state.**
3. **The queue carries work, not business truth.**
4. **Workers have bounded concurrency.**
5. **Every participant program gets a disposable sandbox.**
6. **Runtime images are immutable and versioned.**
7. **Large blobs stay out of PostgreSQL.**
8. **Retries are only for transient infrastructure failures.**
9. **Admission control prevents overload from becoming a cascading failure.**
10. **The deployment starts simple and scales horizontally where needed.**

## 2. Logical Architecture

```mermaid
flowchart TB
    U[Participant]
    LB[Cloud Load Balancer]
    API[FastAPI Stateless API]
    PG[(PostgreSQL)]
    R[(Redis Queue)]
    W[Worker Pool]
    IMG[Immutable Runtime Images]
    SB[Sandbox Executor]
    OS[(Object Storage)]
    MON[Metrics + Logs + Traces]

    U --> LB --> API
    API --> PG
    API --> R
    API --> U
    R --> W
    W --> PG
    W --> IMG
    W --> SB
    W --> OS
    API --> MON
    W --> MON
    SB --> MON
```

## 3. Deployment Topology

```mermaid
flowchart LR
    subgraph Public
      LB[HTTPS Load Balancer]
    end

    subgraph AppSubnet[Private Application Network]
      API1[API 1]
      API2[API 2]
      REDIS[Redis]
      PG[(PostgreSQL)]
    end

    subgraph ExecSubnet[Private Execution Network]
      W1[Worker Node]
      W2[Worker Node]
      WN[Worker Node N]
      CACHE[Image Cache / Registry Access]
    end

    OBJ[(Object Storage)]

    LB --> API1
    LB --> API2
    API1 --> REDIS
    API2 --> REDIS
    API1 --> PG
    API2 --> PG
    REDIS --> W1
    REDIS --> W2
    REDIS --> WN
    W1 --> OBJ
    W2 --> OBJ
    WN --> OBJ
    W1 --> CACHE
    W2 --> CACHE
    WN --> CACHE
```

Execution nodes should be isolated from the public internet as much as practical. Participant containers have no network access even when the host itself needs limited egress for image management or telemetry.

## 4. Component Responsibilities

### 4.1 Load Balancer

- TLS termination.
- Request routing.
- Health checks.
- Optional rate limiting/WAF.

### 4.2 FastAPI API

Responsibilities:

- Authentication/authorization.
- Request validation.
- Admission control.
- Submission creation.
- Status retrieval.
- Problem/language metadata endpoints.

Non-responsibilities:

- Compilation.
- Running user code.
- Docker lifecycle polling.

### 4.3 PostgreSQL

Stores durable relational metadata:

- users/participants;
- problems;
- languages;
- submissions;
- test cases metadata;
- test-case results;
- execution versions/configuration.

PostgreSQL should use a connection pool and prepared/parameterized queries.

### 4.4 Redis Queue

Redis is the transient scheduling layer. A queue item should contain a small payload:

```json
{
  "submission_id": "01J...",
  "attempt": 1
}
```

The queue must not become a second database containing the entire submission.

### 4.5 Worker

Workers are trusted backend processes that orchestrate the sandbox. Each worker:

1. pulls a submission job;
2. claims the submission atomically;
3. loads all required metadata in as few queries as practical;
4. executes the sandbox;
5. persists the final result;
6. acknowledges the queue job;
7. cleans up all transient resources.

### 4.6 Sandbox Executor

A sandbox is created per submission. It is:

- non-root;
- no network;
- read-only root where supported;
- capability-restricted;
- CPU-limited;
- memory-limited;
- PID-limited;
- wall-time-limited;
- mounted with an ephemeral workspace;
- forcibly destroyed after completion.

## 5. Execution State Machine

```mermaid
stateDiagram-v2
    [*] --> QUEUED
    QUEUED --> RUNNING: worker claims job
    RUNNING --> COMPILING: compiled language
    RUNNING --> EXECUTING: interpreted language
    COMPILING --> EXECUTING: compile success
    COMPILING --> COMPILE_ERROR: compile failure
    EXECUTING --> ACCEPTED: all tests pass
    EXECUTING --> WRONG_ANSWER: output mismatch
    EXECUTING --> RUNTIME_ERROR: non-zero runtime failure
    EXECUTING --> TIME_LIMIT: timeout
    EXECUTING --> MEMORY_LIMIT: memory exceeded
    RUNNING --> SYSTEM_ERROR: infrastructure failure
    EXECUTING --> SYSTEM_ERROR: infrastructure failure
    SYSTEM_ERROR --> QUEUED: bounded retry
    COMPILE_ERROR --> [*]
    ACCEPTED --> [*]
    WRONG_ANSWER --> [*]
    RUNTIME_ERROR --> [*]
    TIME_LIMIT --> [*]
    MEMORY_LIMIT --> [*]
```

## 6. Hot Path Optimization

### Submission admission

Target operation count for a normal request:

- 1 PostgreSQL transaction to create the submission.
- 1 queue enqueue.
- 1 HTTP response.

Avoid:

- fetching the same problem/language multiple times;
- writing audit rows synchronously for every substep;
- pushing full source code through Redis.

### Worker hot path

Prefer:

- one metadata read transaction;
- one source retrieval;
- one test-case batch read;
- one sandbox execution sequence;
- one result write transaction;
- one queue acknowledgement.

For a problem with 1,000 test cases, do **not** execute 1,000 database queries. Load required test data in one bounded query or a streaming/batched query and keep the queue payload small.

## 7. Sandbox Resource Model

Example baseline for a contest language:

```text
CPU:       0.5 vCPU
Memory:    128 MiB
PIDs:      64
Network:   disabled
Filesystem: read-only root + ephemeral workspace
Wall time: problem-defined, e.g. 1–5 s
User:      nobody / dedicated unprivileged UID
Caps:      all dropped unless explicitly required
```

These values are examples. Real limits must be benchmarked against the contest's language and problems.

## 8. Docker Invocation Strategy

The conceptual runtime should resemble:

```bash
docker run --rm \
  --network none \
  --memory=128m \
  --cpus=0.5 \
  --pids-limit=64 \
  --read-only \
  --user 65532:65532 \
  --cap-drop=ALL \
  --tmpfs /tmp:rw,noexec,nosuid,size=16m \
  --mount type=bind,src=$WORKSPACE,dst=/workspace,readonly \
  runtime-image@sha256:<digest> \
  /runner/entrypoint
```

The actual implementation should use a Docker SDK/library from Python rather than constructing shell strings. The worker should wait for completion rather than repeatedly polling container state.

## 9. Queue and Backpressure Design

```mermaid
flowchart LR
    A[API] -->|accept if capacity policy allows| Q[Queue]
    Q --> W[Worker Pool]
    W --> B{Capacity available?}
    B -->|yes| X[Execute]
    B -->|no| H[Wait / scale / reject upstream]
```

Recommended autoscaling signals:

- queue depth;
- queue age;
- worker CPU utilization;
- worker memory pressure.

The scaling controller should avoid scaling only on raw request count because execution cost varies by language and problem.

## 10. Idempotency and Duplicate Delivery

Queues can redeliver messages. The worker therefore cannot assume exactly-once delivery.

Use:

- atomic status transition `QUEUED -> RUNNING`;
- attempt number;
- final-state guard;
- deterministic result write;
- idempotent cleanup.

A stale worker finishing after a newer retry must not overwrite the final state.

## 11. Database Access Strategy

### Read patterns

1. `GET /submissions/{id}` — one primary-key/index lookup.
2. Worker metadata load — one query joining submission, problem and language metadata where appropriate.
3. Test cases — one indexed query returning all required cases for a problem/version.
4. Finalization — one atomic update plus optional bulk result insert.

### Anti-patterns

```text
for test_case in test_cases:
    SELECT test_case WHERE id = ?
```

```text
while container.status != exited:
    container.status
    sleep(100ms)
```

```text
for field in result:
    SELECT field FROM submissions WHERE id = ?
```

The platform should batch data access and use blocking completion events rather than loops of remote calls.

## 12. Storage Strategy

### PostgreSQL

Use for structured metadata, state and compact metrics.

### Object storage

Use for:

- large source archives if needed;
- large stdout/stderr;
- diagnostic artifacts;
- optional replay packages.

Use lifecycle policies to expire temporary artifacts automatically.

### Redis

Use for queueing, short-lived coordination and optionally rate-limit counters. Do not use Redis as the authoritative submission record.

## 13. Caching

Cache only data that is safe and useful to cache:

- immutable language definitions;
- immutable problem configuration;
- runtime image mappings;
- static metadata.

Do not aggressively cache submission status in a way that makes correctness difficult. A database primary-key lookup is already cheap.

## 14. Scaling Tiers

### Tier 1 — Recruitment/demo

- 1 API deployment with 2 replicas.
- 1 PostgreSQL instance.
- 1 Redis instance.
- 1–2 execution nodes.
- Object storage for large artifacts.

### Tier 2 — Event load

- Autoscaled API replicas.
- Managed PostgreSQL with adequate connection pool.
- Redis with persistence appropriate to queue semantics.
- Autoscaled execution worker pool.
- Dedicated worker subnet/node group.

### Tier 3 — Large-scale judge

- Regional worker pools.
- Per-language queues where workloads become heterogeneous.
- More advanced sandboxing/microVMs.
- Read replicas for operator/reporting workloads.
- Dedicated observability pipeline.

Do not jump to Tier 3 until measurements prove the simpler architecture is insufficient.

## 15. Cloud-Agnostic Mapping

| Logical Component | Low-cost managed option examples |
|---|---|
| Load balancer | Cloud managed LB |
| API | Container service / VM autoscaling |
| PostgreSQL | Managed PostgreSQL |
| Queue | Managed Redis-compatible queue or Redis |
| Object storage | S3-compatible object storage |
| Workers | Autoscaled VM/container node pool |
| Registry | Managed OCI registry |
| Monitoring | Native cloud metrics/logs |

The implementation should avoid hard-coding business logic to one cloud provider.

## 16. Why Not Kubernetes Immediately?

Kubernetes is excellent when cluster orchestration complexity is justified. For a recruitment project and a bursty club event, it also introduces:

- control-plane complexity;
- more manifests and networking concerns;
- more operational surface;
- potentially higher baseline cost;
- more opportunities to hide the core sandbox engineering behind infrastructure.

The architecture should be container-native and Kubernetes-ready, but the first deployment can use a simpler autoscaled worker pool. This is more cost-effective and easier to prove correct.

## 17. Why Not Kafka?

The workload needs a durable work queue, not a high-volume event streaming platform. Redis-backed jobs are sufficient for the first implementation. Kafka becomes interesting only when independent consumers, replayable event streams, or very high throughput justify it.

## 18. Availability Target

For a time-bounded event, prioritize execution correctness and graceful degradation over expensive multi-region redundancy.

A sensible target is:

- API statelessness for rapid replacement;
- queue durability appropriate to the event;
- automated worker replacement;
- database backups;
- no single participant execution affecting another.

## 19. Threat Model Summary

| Threat | Control |
|---|---|
| Infinite loop | wall-clock timeout + process kill |
| Fork bomb | PID limit |
| Memory exhaustion | hard memory limit |
| CPU abuse | CPU quota |
| Host filesystem access | isolated workspace + restricted mounts |
| Network abuse | network disabled |
| Privilege escalation | non-root + drop capabilities + hardened host |
| Resource persistence | disposable sandbox + cleanup |
| Queue spam | authentication + rate limits + admission control |
| Duplicate jobs | idempotent state machine |
| Image drift | immutable digest pinning |

## 20. Architecture Decision Record Summary

| Decision | Choice | Reason |
|---|---|---|
| API | FastAPI | Async, simple, typed, easy to containerize |
| Queue | Redis | Lightweight, inexpensive, enough for contest workload |
| DB | PostgreSQL | Strong transactions, indexing, relational integrity |
| Runtime | Docker-compatible sandbox | Familiar, reproducible, strong operational tooling |
| Storage | Object storage | Cheap for large blobs |
| Execution model | Async workers | Keeps API latency independent from code runtime |
| Scaling | Queue-depth-driven workers | Matches actual compute demand |
| First deployment | Managed container/VM + autoscaling | Lower complexity/cost than full Kubernetes |

---

# 21. Scalability and Code-Quality Standards

## 21.1 Query and indexing architecture rules

All high-frequency database access paths must be designed from the API query shape backward.

| Access pattern | Required strategy |
|---|---|
| Submission by ID | Primary-key lookup |
| User submission history | `(user_id, created_at DESC, id DESC)` keyset index |
| Problem submission history | `(problem_id, created_at DESC, id DESC)` index when required |
| Queued/retry reconciliation | Partial index on actionable statuses |
| Test cases for a problem/version | `(problem_id, version, case_no)` index |
| Test-case results by submission | Composite PK `(submission_id, test_case_id)` |
| Test-case results by test case | Secondary index only if operator/reporting queries require it |

Indexes must be reviewed against actual query plans. Every new index should document the query it accelerates and the write/storage cost it introduces.

## 21.2 Pagination architecture

User-facing and operator-facing list endpoints must use cursor/keyset pagination for large or growing collections.

```text
WHERE (created_at, id) < (:cursor_created_at, :cursor_id)
ORDER BY created_at DESC, id DESC
LIMIT :page_size
```

Rules:

- Maximum page size is enforced server-side.
- Cursor contents are opaque to clients.
- Ordering must be deterministic; use a unique tie-breaker such as `id`.
- Do not expose arbitrary `OFFSET` controls for large datasets.
- The query and index must use the same leading columns and ordering.

## 21.3 Hot-path query budgets

Target the following normal execution shape:

```text
API submission:
  1 DB transaction + 1 queue enqueue

Worker:
  1 atomic claim
  1 metadata read
  1 bounded test-case batch read
  1 source/object retrieval path
  1 execution sequence
  1 finalization transaction
  1 queue acknowledgement

Status API:
  1 indexed submission lookup
```

These are engineering targets, not reasons to introduce unsafe denormalization or fragile code. When a query count changes, benchmark and explain the reason.

## 21.4 N+1 prevention

Never perform database access, object-storage reads, Redis calls or Docker state calls inside loops unless the loop is explicitly bounded and the operation is proven necessary.

Bad:

```text
for test_case in test_cases:
    SELECT ... WHERE id = ?
```

Good:

```text
SELECT ...
FROM test_cases
WHERE problem_id = ? AND version = ?
ORDER BY case_no
```

The same principle applies to remote API calls and container state inspection.

## 21.5 Connection and transaction discipline

- Use bounded PostgreSQL pools.
- Reuse Redis and HTTP clients.
- Keep transactions short.
- Never hold a database transaction open while participant code executes.
- Use conditional atomic state transitions instead of application-level check-then-update races.
- Never increase connection counts merely to hide slow queries.

## 21.6 Caching strategy

Cache immutable metadata close to consumers:

```text
language definition
runtime image digest
problem configuration
checker configuration
```

Submission state remains authoritative in PostgreSQL. Stale result caches must not change correctness.

## 21.7 Stateless scaling

API nodes must remain stateless. No submission execution state may exist only in process memory.

Workers may keep local image caches and bounded temporary files, but durable submission truth remains PostgreSQL and work scheduling remains Redis.

## 21.8 Capacity model

Define worker capacity using both CPU and memory:

```text
concurrency_by_cpu    = floor(host_cpu / sandbox_cpu_limit)
concurrency_by_memory = floor(host_memory / sandbox_memory_limit)
max_concurrency       = min(cpu_limit, memory_limit) - safety_headroom
```

Actual limits must be benchmarked. The worker must leave headroom for the operating system, Docker/runtime overhead and telemetry.

## 21.9 Deployment scalability

The baseline deployment is intentionally simple and horizontally scalable:

```text
Load Balancer
      |
  API x N
      |
 Redis Streams
      |
Worker x K
      |
Ephemeral Sandboxes
      |
PostgreSQL + Object Storage
```

Scale workers first when the bottleneck is execution capacity. Scale API replicas when request latency/throughput is the bottleneck. Scale PostgreSQL only after measuring database saturation.

## 21.10 When to introduce more infrastructure

Do not introduce a new service solely because it sounds more scalable.

Add complexity only after evidence shows:

1. current architecture is the bottleneck;
2. the new component solves the measured bottleneck;
3. operational cost and failure modes are understood;
4. the component can be removed or replaced without rewriting business logic.
