# Backend Structure — Remote Runtime Environment (RRE)

## 1. Recommended Repository Layout

```text
rre/
├── app/
│   ├── main.py
│   ├── api/
│   │   ├── deps.py
│   │   ├── routes/
│   │   │   ├── submissions.py
│   │   │   ├── problems.py
│   │   │   └── languages.py
│   │   └── errors.py
│   ├── core/
│   │   ├── config.py
│   │   ├── logging.py
│   │   ├── security.py
│   │   └── metrics.py
│   ├── db/
│   │   ├── session.py
│   │   ├── models/
│   │   │   ├── submission.py
│   │   │   ├── problem.py
│   │   │   ├── language.py
│   │   │   └── result.py
│   │   └── repositories/
│   │       ├── submissions.py
│   │       ├── problems.py
│   │       └── test_cases.py
│   ├── schemas/
│   │   ├── submission.py
│   │   ├── problem.py
│   │   └── language.py
│   ├── services/
│   │   ├── submission_service.py
│   │   ├── judge_service.py
│   │   ├── test_service.py
│   │   └── result_service.py
│   ├── queue/
│   │   ├── client.py
│   │   └── jobs.py
│   ├── sandbox/
│   │   ├── executor.py
│   │   ├── docker_executor.py
│   │   ├── limits.py
│   │   ├── command_builder.py
│   │   ├── output_checker.py
│   │   └── cleanup.py
│   └── workers/
│       ├── runner.py
│       ├── worker_pool.py
│       └── handlers.py
├── migrations/
│   └── versions/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── security/
│   └── load/
├── infra/
│   ├── docker/
│   │   ├── api.Dockerfile
│   │   └── worker.Dockerfile
│   ├── compose/
│   │   └── docker-compose.yml
│   └── terraform/
├── scripts/
│   ├── seed_languages.py
│   ├── seed_problem.py
│   └── pre_pull_images.py
├── .env.example
├── pyproject.toml
└── README.md
```

## 2. Layering

```mermaid
flowchart TB
    R[API Routes] --> S[Services]
    S --> Repo[Repositories]
    S --> Q[Queue]
    S --> J[Judge Service]
    J --> SB[Sandbox Abstraction]
    Repo --> DB[(PostgreSQL)]
    Q --> Redis[(Redis)]
    SB --> Docker[Docker Runtime]
    Docker --> C[Ephemeral Container]
```

Rules:

- Routes handle HTTP concerns only.
- Services contain business logic.
- Repositories contain database access.
- Sandbox interfaces hide Docker-specific implementation details.
- Workers call services; services do not spawn background threads silently.

This makes Docker replaceable and testing possible without starting real containers in every unit test.

## 3. API Layer

### Submission endpoint

```python
@router.post("/v1/submissions", status_code=202)
async def create_submission(payload: SubmissionCreate, service: SubmissionService = Depends()):
    return await service.enqueue_submission(payload)
```

The route should not:

- compile code;
- start containers;
- block until execution completes;
- perform multiple redundant reads.

### Status endpoint

```python
@router.get("/v1/submissions/{submission_id}")
async def get_submission(submission_id: UUID, service: SubmissionService = Depends()):
    return await service.get_submission(submission_id)
```

Expected database behavior: a single indexed lookup.

## 4. Service Layer

### `SubmissionService`

Responsibilities:

- validate submission command;
- create durable `QUEUED` row;
- enqueue job;
- return submission ID;
- fetch complete submission status.

### `JudgeService`

Responsibilities:

- coordinate compilation/execution/checking;
- map runtime outcomes to domain verdicts;
- create the final result object;
- persist a final state atomically.

### `SandboxExecutor`

Interface:

```python
class SandboxExecutor(Protocol):
    async def execute(self, request: ExecutionRequest) -> ExecutionResult: ...
```

Implementation:

```text
SandboxExecutor
      |
      +--> DockerSandboxExecutor
      +--> FutureMicroVMSandboxExecutor
```

This keeps infrastructure replaceable.

## 5. Queue Worker Design

Use a fixed/constrained worker pool per node.

```python
semaphore = asyncio.Semaphore(MAX_CONCURRENT_EXECUTIONS)


async def handle_job(job):
    async with semaphore:
        await judge_service.run(job)
```

The actual concurrency should be derived from measured CPU/memory availability, not set arbitrarily high.

### Worker lifecycle

```mermaid
sequenceDiagram
    participant Q as Redis
    participant W as Worker
    participant DB as PostgreSQL
    participant S as Sandbox

    Q->>W: job(submission_id)
    W->>DB: atomic claim QUEUED -> RUNNING
    DB-->>W: claimed
    W->>DB: load submission/problem/language/test cases
    DB-->>W: execution metadata
    W->>S: start isolated sandbox
    S-->>W: compile/execute result
    W->>DB: atomic finalization
    W->>S: cleanup
    W->>Q: ACK
```

## 6. Important Concurrency Rule

Do not use unbounded `asyncio.gather()` for submissions:

```python
# BAD
await asyncio.gather(*(run_job(job) for job in jobs))
```

Use bounded concurrency:

```python
# GOOD
sem = asyncio.Semaphore(MAX_CONCURRENT_EXECUTIONS)


async def bounded(job):
    async with sem:
        return await run_job(job)
```

For multiple worker nodes, the queue provides cross-node distribution while each node protects its own resources with a local semaphore.

## 7. Sandbox Execution Pipeline

```mermaid
flowchart LR
    A[Submission] --> V[Validate]
    V --> P[Prepare Workspace]
    P --> C[Compile if needed]
    C -->|success| E[Execute]
    C -->|failure| CE[COMPILE_ERROR]
    E --> O[Collect Output + Metrics]
    O --> CH[Check Output]
    CH --> F[Finalize Verdict]
    F --> CL[Cleanup]
```

### Recommended `ExecutionRequest`

```python
@dataclass(frozen=True)
class ExecutionRequest:
    submission_id: UUID
    runtime_image: str
    source_path: str
    test_inputs: list[bytes]
    time_limit_ms: int
    memory_limit_mb: int
    pid_limit: int
    output_limit_bytes: int
```

The worker should validate all fields before passing them to the runtime.

## 8. Command Safety

Never construct a shell command using raw participant text:

```python
# BAD
os.system(f"python {user_filename}")
```

Prefer argument arrays:

```python
subprocess_exec(
    ["python", "/workspace/main.py"],
    ...,
)
```

The same principle applies to Docker SDK calls: pass structured values rather than interpolated shell commands.

## 9. Docker Executor Design

The Docker executor should:

1. allocate a unique temporary workspace;
2. write source code with restrictive permissions;
3. create or use a pre-pulled image;
4. start with all limits applied;
5. wait for completion;
6. collect bounded stdout/stderr;
7. capture exit status and timing;
8. enforce an external watchdog timeout;
9. kill the container on timeout;
10. remove the container and workspace in `finally`.

### Cleanup invariant

Every path must converge on cleanup:

```python
container = None
workspace = None
try:
    workspace = create_workspace()
    container = start_container(workspace)
    return await wait_and_collect(container)
finally:
    if container is not None:
        remove_container(container)
    if workspace is not None:
        remove_workspace(workspace)
```

## 10. Output Checking

The checker should be deterministic and isolated from participant code.

Typical modes:

- exact normalized text comparison;
- token comparison;
- numeric tolerance comparison;
- custom checker process in a separate sandbox.

The checker must have its own resource limits when custom checkers are allowed.

## 11. Error Taxonomy

Use domain-level errors instead of exposing Docker/library exceptions directly:

```text
SubmissionError
├── ValidationError
├── AdmissionRejected
├── CompileError
├── WrongAnswer
├── RuntimeError
├── TimeLimitExceeded
├── MemoryLimitExceeded
├── OutputLimitExceeded
└── InfrastructureError
```

Map infrastructure-specific exceptions at the sandbox boundary.

## 12. Transaction Strategy

### Admission

```text
BEGIN
  INSERT submission(status=QUEUED)
COMMIT
enqueue submission_id
```

For stronger consistency between DB and queue, use an **outbox pattern** only if measurements or failure analysis show it is necessary. The initial version can use a small transaction + queue publish with compensating handling, because introducing an outbox adds a polling/dispatch subsystem.

### Finalization

```sql
UPDATE submissions
SET status = 'ACCEPTED',
    verdict = 'ACCEPTED',
    finished_at = NOW(),
    execution_time_ms = :execution_time_ms
WHERE id = :id
  AND status IN ('RUNNING', 'RETRYING');
```

If zero rows are affected, another worker may already have finalized the submission.

## 13. Database Efficiency Rules

- Use one connection per request/task from the pool.
- Never open a new database connection for every query.
- Keep transactions short.
- Use indexes that match actual filters.
- Select only required columns.
- Batch test-case retrieval.
- Use bulk inserts for many result rows.
- Avoid ORM lazy-loading in loops.
- Disable accidental N+1 behavior by reviewing query counts in integration tests.

### Query-count test example

```python
with assert_query_count(max_queries=4):
    result = await worker.load_execution_context(submission_id)
```

Exact limits should be tuned to the implementation, but query-count tests make performance regressions visible during development.

## 14. Database Connection Pooling

Use a bounded pool. Too many connections can degrade PostgreSQL rather than improve throughput.

Example starting point per API replica:

```text
pool_size       = 10
max_overflow    = 5
pool_timeout_s  = 2
```

These are starting values, not universal truths. Total possible connections must be considered across all API and worker replicas.

## 15. Caching and Config

Configuration should be immutable per process deployment where practical:

```text
LANGUAGE_IMAGE_PYTHON = python-runtime@sha256:...
DEFAULT_PID_LIMIT = 64
DEFAULT_OUTPUT_LIMIT = 1 MiB
```

Do not reload configuration from the database on every submission.

## 16. Testing Strategy

### Unit tests

- verdict mapping;
- limit validation;
- output checking;
- state transition logic;
- command construction.

### Integration tests

- API + PostgreSQL + Redis;
- worker + sandbox;
- retry/idempotency;
- cleanup on all failure paths.

### Security tests

Attempt:

- infinite loop;
- fork bomb;
- memory allocation attack;
- filesystem traversal;
- network access;
- reading environment secrets;
- process inspection;
- symlink escape;
- oversized output.

### Load tests

Measure:

- submissions/sec;
- queue wait p50/p95/p99;
- execution throughput;
- API latency;
- database utilization;
- worker CPU/memory;
- cost per 1,000 submissions.

## 17. Recommended Python Stack

| Layer | Choice |
|---|---|
| API | FastAPI + Pydantic |
| HTTP server | Uvicorn/Gunicorn-equivalent process model |
| DB | PostgreSQL |
| DB driver | psycopg / async-capable PostgreSQL driver |
| ORM | SQLAlchemy 2.x or SQLModel if team prefers simplicity |
| Migrations | Alembic |
| Queue | Redis-based worker queue |
| Runtime control | Docker SDK for Python |
| Metrics | Prometheus-compatible metrics |
| Testing | Pytest |
| Packaging | `pyproject.toml` |

Keep the stack intentionally small.

## 18. Configuration Separation

### Build-time

- dependency versions;
- runtime code;
- image definitions.

### Runtime

- database URL;
- Redis URL;
- storage bucket;
- concurrency limits;
- resource limits;
- observability endpoints.

Secrets come from a secret manager or environment injection, never from Git.

## 19. Performance Budget

Suggested starting targets for the event:

| Metric | Target |
|---|---:|
| Submission acknowledgement | < 200 ms p95 excluding external network |
| Status lookup | < 50 ms p95 at warm DB |
| Queue overhead | < 50 ms median |
| Sandbox startup | benchmark; minimize with warm image cache |
| Cleanup success | > 99.9% |
| API error rate | < 0.1% excluding intentional 4xx |

Targets should be validated under realistic load rather than claimed from local development.

## 20. Deployment Artifacts

Every deployment should produce:

- versioned API image;
- versioned worker image;
- immutable runtime image digests;
- database migration version;
- infrastructure configuration;
- environment variable contract;
- health check endpoints;
- rollback version.

## 21. Health Checks

### Liveness

Process is responsive.

### Readiness

API can reach required dependencies or explicitly degrade.

### Worker health

Worker heartbeat + queue consumer status + resource pressure.

A sandbox execution must never be used as the liveness check for the API.

---

# 22. Scalability and Code-Quality Implementation Rules

## 22.1 Layer boundaries are mandatory

```text
Routes -> Services -> Repositories / Adapters
                         |
                         +-> PostgreSQL
                         +-> Redis
                         +-> Object Storage
                         +-> Sandbox
```

Routes must contain HTTP concerns only. Services own business rules and state transitions. Repositories own SQL/data access. Infrastructure adapters own external-system details.

Do not allow route handlers to call SQLAlchemy models directly, construct Docker commands, or manipulate Redis protocol details.

## 22.2 Async and blocking I/O

FastAPI request handlers must remain non-blocking. Blocking operations such as Docker SDK calls, filesystem-heavy operations or synchronous SDK calls must be isolated from the event loop using the appropriate worker/executor strategy.

Never run participant compilation/execution inside an API coroutine.

## 22.3 Pagination contract

All list endpoints must define:

```json
{
  "items": [],
  "next_cursor": "opaque-or-null"
}
```

Rules:

- default page size is small and bounded;
- maximum page size is enforced server-side;
- cursor is opaque;
- sort order is deterministic;
- use keyset pagination for large collections;
- never allow arbitrary client-supplied SQL/order clauses.

## 22.4 Query design

Repositories should expose intent-based methods instead of generic "fetch anything" methods.

Example:

```python
async def get_submission_status(submission_id: UUID) -> SubmissionStatus: ...


async def list_user_submissions(
    user_id: UUID,
    cursor: SubmissionCursor | None,
    limit: int,
) -> SubmissionPage: ...
```

This keeps query shape reviewable and makes N+1 regressions easier to detect.

Every hot repository method should have an integration test asserting:

- expected result correctness;
- expected maximum query count;
- use of the intended index/query plan where practical.

## 22.5 SQLAlchemy rules

- Prefer explicit `select()` statements.
- Avoid accidental lazy loading in request/worker loops.
- Use `selectinload`/explicit joins only when the relationship is actually needed.
- Do not fetch `SELECT *` by default.
- Return scalar/projection data for hot endpoints instead of hydrating large ORM graphs.
- Keep transactions explicit and short.

## 22.6 Bulk operations

Whenever multiple related rows are written as one logical operation, use bulk insert/upsert where the database API supports it.

Do not do:

```python
for result in results:
    await repository.insert_result(result)
```

Prefer one transaction with a bulk operation.

## 22.7 Concurrency controls

Every worker node must enforce a hard local semaphore around sandbox executions.

The queue provides distributed work sharing; the semaphore protects node resources.

Never use:

```python
asyncio.gather(*(run_job(job) for job in jobs))
```

without a strict bounded concurrency layer.

## 22.8 Retries

Retry only transient infrastructure failures.

Do not retry:

- compile errors;
- wrong answers;
- runtime errors caused by participant code;
- deterministic time/memory/output limit failures.

Retries must be bounded and idempotent.

## 22.9 Object storage usage

Use object storage for large source archives, verbose logs and diagnostic artifacts. PostgreSQL should retain object keys and compact metrics, not large blobs.

Object keys must be deterministic enough for cleanup/audit but must not expose secrets or raw participant data in URLs.

## 22.10 Code quality gates

Before a change is considered complete:

- formatting passes;
- linting passes;
- type checking passes for typed modules;
- unit tests pass;
- relevant integration tests pass;
- security tests pass for sandbox changes;
- query-count tests pass for database changes;
- no debug prints or ad-hoc shell execution remain;
- no secrets are present;
- documentation matches behavior.

## 22.11 Observability without noisy logging

Logs should be structured and useful. Do not log entire source files, full hidden test inputs, secrets or unlimited stdout/stderr.

Every submission execution must include a correlation ID, submission ID and worker/execution identifier where appropriate.
