# Implementation Plan — Remote Runtime Environment (RRE)

**Project:** GDG VIT Chennai Speed-Coding Event  
**Scope:** Backend-first implementation + backend testing. Minimal frontend is intentionally deferred.  
**Primary priorities:** security, deterministic execution, maximum practical scalability, cost efficiency, low latency, and prevention of N+1/unnecessary infrastructure calls.

---

## 0. Source of Truth and Design Alignment

This implementation plan consolidates the existing project documents:

- `prd.md` — product requirements, functional/non-functional goals, security, reliability, observability and acceptance criteria.
- `architecture.md` — logical/deployment architecture, sandbox boundary, queue/worker strategy, scaling tiers and architecture decisions.
- `backend_structure.md` — repository layout, service/repository boundaries, worker lifecycle, sandbox abstraction and testing strategy.
- `database_structure.md` — BCNF PostgreSQL model, candidate keys/functional dependencies, indexes, hot queries, transactions, pagination, connection budgeting and retention.

The implementation should preserve the existing key decision:

```text
Stateless FastAPI API
        |
        +--> PostgreSQL (durable truth)
        |
        +--> Redis Streams (transient work queue)
        |
        +--> Object Storage (large blobs)
        |
        +--> Execution Worker Pool
                    |
                    +--> Docker sandbox per submission
```

The system must remain cloud-agnostic and should not introduce Kubernetes, Kafka, service meshes or multiple databases until benchmarking proves they are necessary.

---

# 1. Implementation Strategy

Build in thin vertical slices instead of implementing every layer independently.

### Slice 1 — API admission

`POST /v1/submissions` validates the request, writes one `QUEUED` submission row and enqueues a tiny Redis job containing IDs only.

### Slice 2 — Worker execution

A worker claims the submission atomically, loads execution metadata in bounded queries, runs code inside the sandbox, evaluates output and finalizes the result.

### Slice 3 — Result retrieval

`GET /v1/submissions/{id}` returns the complete status/result using an indexed lookup, without polling Docker or Redis.

### Slice 4 — Hardening

Add security tests, failure handling, idempotency, metrics, load tests, deployment automation and cost controls.

This order gets a working backend quickly while keeping every later optimization compatible with the same API contract.

---

# 2. Concrete Technology Choices

The existing documents intentionally keep the stack small. For implementation, use the following concrete choices:

| Layer | Choice | Why |
|---|---|---|
| API | FastAPI | Async, typed, low ceremony |
| Validation | Pydantic v2 | Typed request/response contracts |
| DB | PostgreSQL | Durable state, transactions, relational integrity |
| DB access | SQLAlchemy 2.x + psycopg 3 | Mature ORM/query builder + async support |
| Migrations | Alembic | Reproducible schema changes |
| Queue | Redis Streams + consumer groups | Small payloads, ACKs, consumer recovery, low operational cost |
| Redis client | redis-py asyncio | One client/library for async Redis work |
| Object storage | S3-compatible API | Cheap scalable blob storage |
| Sandbox | Docker SDK for Python | Programmatic runtime control; no shell interpolation |
| Metrics | Prometheus-compatible metrics | Low-overhead operational visibility |
| Tests | Pytest | Unit/integration/security/load test organization |
| API server | Uvicorn | Simple local and production container runtime |
| Packaging | `pyproject.toml` | Reproducible dependency management |
| Local environment | Docker Compose | One-command backend dependencies |
| CI | GitHub Actions (or equivalent) | Automated test/security/build pipeline |

### Important implementation rule

The API process must never execute participant code. All untrusted execution happens in a worker-owned sandbox.

---

# 3. Target Repository Layout

Implement the backend using the existing structure, with a few concrete additions for configuration, queue reliability and testing:

```text
rre/
├── app/
│   ├── main.py
│   ├── api/
│   │   ├── deps.py
│   │   ├── errors.py
│   │   └── routes/
│   │       ├── submissions.py
│   │       ├── problems.py
│   │       └── languages.py
│   ├── core/
│   │   ├── config.py
│   │   ├── logging.py
│   │   ├── security.py
│   │   └── metrics.py
│   ├── db/
│   │   ├── session.py
│   │   ├── models/
│   │   │   ├── user.py
│   │   │   ├── contest.py
│   │   │   ├── problem.py
│   │   │   ├── test_case.py
│   │   │   ├── language.py
│   │   │   ├── language_version.py
│   │   │   ├── submission.py
│   │   │   ├── test_case_result.py
│   │   │   └── execution_summary.py
│   │   └── repositories/
│   │       ├── submissions.py
│   │       ├── problems.py
│   │       ├── languages.py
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
│   │   ├── jobs.py
│   │   └── consumer.py
│   ├── storage/
│   │   ├── object_store.py
│   │   └── local_store.py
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
├── runtime-images/
│   └── python/
│       ├── Dockerfile
│       └── runner/
├── scripts/
│   ├── seed.py
│   ├── pre_pull_images.py
│   ├── inspect_queue.py
│   └── benchmark.py
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── security/
│   ├── api/
│   └── load/
├── infra/
│   ├── docker/
│   │   ├── api.Dockerfile
│   │   └── worker.Dockerfile
│   ├── compose/
│   │   └── docker-compose.yml
│   └── terraform/
├── .env.example
├── pyproject.toml
├── Makefile
└── README.md
```

---

# 4. Phase 0 — Project Bootstrap

**Goal:** Get the backend and its dependencies running locally before implementing business logic.

## Tasks

1. Create the repository and Python package.
2. Add `pyproject.toml` with pinned/direct dependency versions.
3. Configure linting/type checking/formatting.
4. Add Docker Compose for:
   - PostgreSQL
   - Redis
   - S3-compatible local object storage (e.g. MinIO) for local development only
5. Add `.env.example`.
6. Add `/health/live` and `/health/ready`.
7. Configure structured JSON logging and correlation IDs.
8. Add Alembic.
9. Add a test command that can run without a frontend.
10. Add CI to run unit tests, integration tests and image builds.

## Definition of done

```text
make up
make migrate
make test
```

must work from a clean checkout.

---

# 5. Phase 1 — Database Implementation

The database is durable truth. Do not put queue state, large logs or compiled binaries in PostgreSQL.

## 5.1 Implement schema

Create the BCNF model defined in `database_structure.md`:

```text
users
contests
problems
test_cases
languages
language_versions
submissions
test_case_results
execution_summaries
```

Maintain the existing foreign keys, checks and unique constraints.

### BCNF enforcement

For every table, record candidate keys and the functional dependencies they enforce. A non-trivial dependency must never have a non-superkey determinant. In practice:

- keep natural identifiers such as `external_ref`, language `code`, and scoped problem codes behind `UNIQUE` constraints;
- keep runtime image digests unique so an immutable image digest identifies exactly one runtime version;
- keep (`problem_id`, `version`, `case_no`) unique for test-case identity;
- keep (`submission_id`, `test_case_id`) as the complete result key;
- never copy contest, language, runtime-image or problem-limit attributes into `submissions`;
- never add descriptive attributes to a relation merely because a join would be inconvenient.

The implementation must include a schema-review test/documentation step that checks every new determinant against the BCNF rule before a migration is merged.

## 5.2 Migration order

Use the existing migration strategy:

```text
001_initial_schema
002_indexes
003_submission_state_constraints
004_execution_summary
005_bcnf_constraints_and_candidate_keys
006_retention_metadata
```

The exact migration count can change during implementation, but production changes must always go through Alembic.

## 5.3 Indexes

Implement indexes that match real queries:

- `submissions(user_id, created_at DESC, id DESC)` for participant history/keyset pagination.
- `submissions(problem_id, created_at DESC)` for problem-level access.
- Partial `submissions(status, created_at)` for reconciliation/operational scans.
- `test_cases(problem_id, version, case_no)` for one-shot ordered test loading.
- `test_case_results(test_case_id)` for operational/reporting access.

Do not add indexes just because a column exists. Every index has write, memory and storage costs.

## 5.4 Repository implementation

Repositories should expose purpose-built methods, not arbitrary query building everywhere.

Example responsibilities:

```text
SubmissionRepository.create_queued()
SubmissionRepository.claim_for_execution()
SubmissionRepository.finalize_if_active()
SubmissionRepository.get_status()
ProblemRepository.get_execution_context()
TestCaseRepository.list_for_problem_version()
```

## 5.5 Query-count guardrails

Add integration tests that count SQL statements for critical paths.

Targets:

| Operation | Target query behavior |
|---|---:|
| Submission creation | 1 DB transaction |
| Status lookup | 1 indexed query |
| Execution context | 1 bounded relational query + 1 test-case query |
| Finalization | 1 transaction; bulk result insert |
| 1,000 test cases | Never 1,000 SQL queries |

Explicitly forbid ORM lazy-loading inside loops.

## 5.6 Performance verification

For hot queries, store benchmark evidence in the README/recruitment demo:

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, status, verdict
FROM submissions
WHERE id = :submission_id;
```

and:

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, case_no, input_object_key, expected_object_key
FROM test_cases
WHERE problem_id = :problem_id
  AND version = :version
ORDER BY case_no;
```

---

# 6. Phase 2 — Object Storage and Submission Source Handling

Do not push full source code through Redis.

## Flow

```text
client
  |
  v
API validates source
  |
  v
object storage: submissions/<date>/<submission_id>/source
  |
  v
PostgreSQL stores source_object_key
  |
  v
Redis stores submission_id + attempt
```

## Rules

- Enforce a maximum source size at the HTTP layer.
- Generate server-side object keys; never use participant-controlled paths directly.
- Do not trust the uploaded filename.
- Use short-lived object retention for event artifacts.
- For local development, use MinIO; production can use S3-compatible managed storage.

For a small event, source code can technically fit in PostgreSQL, but object storage keeps the relational hot path small and preserves the scale path already defined in the architecture.

---

# 7. Phase 3 — API Layer

Implement only the backend endpoints required for the event.

## 7.1 `POST /v1/submissions`

### Request

```json
{
  "problem_id": 42,
  "language_id": 1,
  "source_code": "print(input())"
}
```

### Flow

```text
HTTP request
   |
   +--> auth + size + schema validation
   |
   +--> resolve problem/language once
   |
   +--> store source artifact
   |
   +--> INSERT submission = QUEUED
   |
   +--> XADD Redis job
   |
   +--> return 202
```

### Optimization rules

- Do not execute or compile source on the request path.
- Do not perform duplicate problem/language queries.
- Do not return large source/log blobs in the response.
- Generate the submission ID before queueing so the queue payload can remain tiny.

### Consistency approach

Start with:

```text
DB commit -> queue publish -> response
```

and add a reconciliation/outbox worker only if failure testing demonstrates an unacceptable `DB committed but job not published` window.

This keeps the initial implementation cheaper and simpler while leaving a clear upgrade path.

## 7.2 `GET /v1/submissions/{submission_id}`

Return the full compact current state using one indexed lookup.

Do not poll Redis or Docker from this endpoint.

## 7.3 Metadata endpoints

Implement only what the backend/test workflow needs:

```text
GET /v1/problems
GET /v1/problems/{problem_id}
GET /v1/languages
```

Hidden test data must never be exposed.

---

# 8. Phase 4 — Redis Queue

Use Redis Streams with a consumer group because the execution queue needs acknowledgement and recovery semantics without adding Kafka-level operational complexity.

## Stream

```text
rre:submissions
```

## Consumer group

```text
rre-workers
```

## Job payload

```json
{
  "submission_id": "01J...",
  "attempt": "1"
}
```

Nothing large goes into the queue.

## Worker flow

```text
XREADGROUP
    |
    v
atomic DB claim QUEUED -> RUNNING
    |
    v
execute
    |
    v
finalize DB transaction
    |
    v
XACK
```

## Failure recovery

- If the worker dies before `XACK`, the message remains pending.
- A recovery loop uses `XAUTOCLAIM` to reclaim stale messages.
- The DB state transition decides whether the recovered job is still executable.
- A final-state guard prevents stale workers from overwriting completed submissions.

## Queue limits

Keep Redis memory bounded. Configure:

- maximum queue size/age policy;
- worker group limits;
- dead-letter/error stream if needed;
- bounded retry count;
- visibility/reclaim timeout longer than the expected execution + cleanup window.

Do not store full source code, test inputs or logs in Redis.

---

# 9. Phase 5 — Sandbox Runtime

This is the security-critical implementation.

## 9.1 Sandbox contract

Implement the existing abstraction first:

```python
class SandboxExecutor(Protocol):
    async def execute(self, request: ExecutionRequest) -> ExecutionResult: ...
```

Then implement:

```text
SandboxExecutor
      |
      +--> DockerSandboxExecutor
      +--> Future MicroVMSandboxExecutor
```

## 9.2 Execution request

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

Validate every field before it reaches Docker.

## 9.3 Container policy

Baseline configuration:

```text
non-root user
network disabled
read-only root filesystem
capabilities dropped
CPU quota
memory limit
PID limit
wall-clock timeout
ephemeral writable workspace
bounded stdout/stderr
no cloud credentials
no host mounts except the dedicated workspace
never mount docker.sock
```

Example conceptual configuration:

```text
docker run --rm
  --network none
  --memory 128m
  --cpus 0.5
  --pids-limit 64
  --read-only
  --cap-drop ALL
  --user <unprivileged-uid>
  --tmpfs /tmp:rw,noexec,nosuid,size=16m
  --mount <workspace>
  <immutable-runtime-image>@sha256:<digest>
```

Do this with the Docker SDK, not a shell string.

## 9.4 Workspace lifecycle

```text
create unique workspace
      |
      v
write source with restrictive permissions
      |
      v
run sandbox
      |
      v
collect bounded output + metrics
      |
      v
finally: kill/remove container + delete workspace
```

The `finally` block is mandatory. Cleanup must execute on success, compile failure, timeout, worker cancellation and Docker exceptions.

## 9.5 Image strategy

Do not pull an image for every submission.

At worker startup/deploy:

1. Verify configured image digest.
2. Pull missing immutable runtime images.
3. Keep them cached locally.
4. Reject execution if the required runtime image is unavailable and policy does not allow it.

This removes avoidable network work from the hot path.

---

# 10. Phase 6 — Deterministic Judge Pipeline

Implement the judge as explicit stages.

```text
VALIDATE
   |
PREPARE
   |
COMPILE (if needed)
   |
EXECUTE TEST CASES
   |
COLLECT METRICS
   |
CHECK OUTPUT
   |
CALCULATE VERDICT
   |
PERSIST
   |
CLEANUP
```

## Determinism requirements

- Runtime images pinned by digest.
- Compiler/interpreter versions pinned.
- Network disabled.
- Fixed inputs.
- Controlled/random seed where randomness is unavoidable.
- Stable output normalization.
- No test dependency on wall-clock time.
- Record runtime image/version and resource limits used.

## Verdict mapping

```text
ACCEPTED
WRONG_ANSWER
COMPILE_ERROR
RUNTIME_ERROR
TIME_LIMIT
MEMORY_LIMIT
OUTPUT_LIMIT
SYSTEM_ERROR
```

Participant-code failures must not trigger infrastructure retries.

---

# 11. Phase 7 — Test-Case Retrieval Without N+1

This is one of the strongest backend optimization points for the recruitment task.

## Correct pattern

Load test-case metadata in one bounded query:

```sql
SELECT
    id,
    case_no,
    input_object_key,
    expected_object_key,
    is_hidden
FROM test_cases
WHERE problem_id = :problem_id
  AND version = :version
ORDER BY case_no;
```

Then fetch the required object data using an efficient batching strategy appropriate to the object store/local cache.

## Forbidden pattern

```text
for case in test_cases:
    SELECT ... WHERE id = case.id
```

## Large test sets

If the number of test cases becomes very large:

- stream rows in bounded batches;
- avoid loading all expected outputs into RAM at once;
- maintain strict output/memory budgets;
- stop evaluating immediately when the final verdict is already determined, where contest rules allow it.

---

# 12. Phase 8 — Finalization and Idempotency

Use a single DB transaction for normal completion.

## Finalization transaction

Conceptually:

```text
BEGIN
  bulk insert/update test_case_results
  upsert execution_summaries
  UPDATE submissions
    SET status = FINISHED,
        verdict = :verdict,
        finished_at = NOW()
    WHERE id = :submission_id
      AND status IN ('RUNNING', 'RETRYING')
COMMIT
```

If the final update affects zero rows, the worker must treat the submission as already finalized by another execution attempt.

## Critical rule

Never hold a DB transaction open while user code is running.

That would pin connections/locks while doing expensive untrusted work and destroy throughput.

---

# 13. Phase 9 — Worker Pool and Concurrency

Worker concurrency must be explicitly bounded.

## Local concurrency

Use an `asyncio.Semaphore` or equivalent worker-pool limiter:

```python
sem = asyncio.Semaphore(MAX_CONCURRENT_EXECUTIONS)


async def bounded(job):
    async with sem:
        return await run_job(job)
```

## How to choose concurrency

Do not start with `CPU count * 10` or another made-up value.

Benchmark a single execution and derive a safe envelope from:

```text
worker node CPU capacity
worker node RAM capacity
sandbox CPU limit
sandbox memory limit
Docker overhead
expected execution duration
safety headroom
```

Example starting point for a small node:

```text
0.5 vCPU per sandbox
128 MiB per sandbox
4 concurrent sandboxes
```

Then benchmark 1, 2, 4, 8 ... concurrent executions and select the knee of the throughput/latency curve.

## Global scaling

```text
API replicas scale with HTTP load
Workers scale with queue depth + queue age + CPU/memory
PostgreSQL scales vertically first
Redis remains lightweight/transient
Object storage scales independently
```

---

# 14. Phase 10 — Admission Control and Backpressure

The backend should fail safely instead of accepting unlimited jobs.

## Admission checks

Before accepting new work:

1. authenticate/authorize;
2. validate payload size;
3. verify the problem/language is active;
4. check queue/worker capacity policy;
5. accept only when the system has an acceptable backlog.

Return:

```text
429 Too Many Requests
```

or:

```text
503 Service Unavailable
```

when overload policy requires rejection.

## Why

An unbounded queue looks scalable until the database, worker nodes or Redis memory explodes. Backpressure is a scalability feature, not a failure.

---

# 15. Phase 11 — Error Handling

Map infrastructure exceptions to domain-level outcomes at the sandbox boundary.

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

## Retry matrix

| Failure | Retry? | Action |
|---|---:|---|
| Compile error | No | Finalize `COMPILE_ERROR` |
| Wrong answer | No | Finalize `WRONG_ANSWER` |
| Runtime error | No | Finalize `RUNTIME_ERROR` |
| Timeout | No | Kill + `TIME_LIMIT` |
| Memory exceeded | No | Kill + `MEMORY_LIMIT` |
| Output exceeded | No | Kill + `OUTPUT_LIMIT` |
| Docker transient failure | Bounded | Requeue |
| DB transient failure | Bounded | Retry transaction |
| Worker crash | Yes | Redis pending-message recovery |
| Queue unavailable on admission | No admission | Return 503/429 |

Retries must always be bounded and idempotent.

---

# 16. Phase 12 — Observability

Add metrics before load testing; otherwise optimization becomes guesswork.

## Required metrics

```text
api_requests_total
api_request_duration_seconds
api_errors_total
queue_depth
queue_age_seconds
jobs_started_total
jobs_completed_total
job_duration_seconds
compile_duration_seconds
sandbox_start_duration_seconds
time_limit_total
memory_limit_total
output_limit_total
sandbox_cleanup_failures_total
worker_concurrency
worker_cpu_utilization
worker_memory_utilization
db_query_duration_seconds
db_pool_in_use
db_pool_waiters
```

Use structured logs with:

```text
request_id / correlation_id
submission_id
attempt
worker_id
problem_id
language_version_id
verdict
execution duration
```

Never log participant source code or hidden test data by default.

---

# 17. Phase 13 — Backend Testing Without Any Frontend

The backend must be fully testable from the CLI and automated test suite.

This is actually better for this task because it lets you prove the architecture independently of UI behavior.

## 17.1 Start the dependencies

```bash
docker compose -f infra/compose/docker-compose.yml up -d
```

Check:

```bash
docker compose ps
```

## 17.3 Verify BCNF and query plans

Before calling the backend production-ready:

1. Document candidate keys for every relation in the schema README.
2. Verify every non-trivial business functional dependency has a candidate-key determinant.
3. Run the hot-query `EXPLAIN (ANALYZE, BUFFERS)` checks from `database_structure.md`.
4. Run the query-count tests to ensure BCNF did not cause accidental ORM N+1 joins.
5. Run migration tests from an empty database and from the previous migration version.

BCNF is a logical design property; indexes and unique constraints are the implementation mechanisms that enforce the intended candidate keys.

## 17.2 Run migrations

```bash
alembic upgrade head
```

## 17.3 Seed a test problem/language

```bash
python scripts/seed.py
```

The seed should create:

```text
1 user
1 contest
1 problem
1 language
1 language version
N test cases
```

## 17.4 Start API locally

```bash
uvicorn app.main:app --reload --port 8000
```

The easiest manual inspection is the generated OpenAPI UI:

```text
http://localhost:8000/docs
```

No frontend application is required. This is only the API's developer/test interface.

---

# 18. Manual API Testing With `curl`

## 18.1 Health check

```bash
curl -i http://localhost:8000/health/live
```

Readiness:

```bash
curl -i http://localhost:8000/health/ready
```

Expected:

```text
HTTP/1.1 200 OK
```

## 18.2 List languages

```bash
curl -s http://localhost:8000/v1/languages | jq
```

## 18.3 List problems

```bash
curl -s http://localhost:8000/v1/problems | jq
```

## 18.4 Submit code

```bash
curl -s -X POST http://localhost:8000/v1/submissions \
  -H 'Content-Type: application/json' \
  -d '{
    "problem_id": 1,
    "language_id": 1,
    "source_code": "print(input())"
  }' | jq
```

Expected response:

```json
{
  "submission_id": "<id>",
  "status": "QUEUED"
}
```

## 18.5 Check status

```bash
curl -s http://localhost:8000/v1/submissions/<submission_id> | jq
```

Repeat manually a few times for the first implementation, then move to automated waiting/tests. Do not implement polling in the production API itself.

## 18.6 Check Redis worker activity

```bash
redis-cli XINFO GROUPS rre:submissions
```

And, for debugging only:

```bash
redis-cli XPENDING rre:submissions rre-workers
```

## 18.7 Watch worker logs

```bash
docker compose logs -f worker
```

The worker should emit structured events like:

```text
job_claimed
sandbox_started
sandbox_finished
submission_finalized
sandbox_cleaned
```

---

# 19. Automated Backend Test Pyramid

## 19.1 Unit tests

Run:

```bash
pytest tests/unit -q
```

Cover:

- request validation;
- limit validation;
- verdict mapping;
- output normalization/checking;
- state transitions;
- queue message parsing;
- Docker configuration construction;
- cleanup behavior;
- retry classification.

Mock Docker here. Unit tests should not require privileged/container runtime access.

## 19.2 API tests

```bash
pytest tests/api -q
```

Use FastAPI's test client or HTTPX to verify:

- `202` submission response;
- invalid payload rejection;
- oversized source rejection;
- status lookup;
- unknown submission;
- metadata endpoints;
- admission/backpressure responses.

## 19.3 Integration tests

```bash
pytest tests/integration -q
```

Run against real:

```text
PostgreSQL
Redis
Docker runtime
```

Verify the complete path:

```text
HTTP -> DB -> Redis -> Worker -> Docker -> DB -> HTTP
```

## 19.4 Query-count tests

Add a test helper that records executed SQL statements.

Example assertion:

```python
with assert_query_count(max_queries=4):
    result = await worker.load_execution_context(submission_id)
```

The exact number should match the final implementation, but the point is to make N+1 regressions fail tests instead of being discovered in production.

---

# 20. Security Test Suite

Create deliberately malicious submissions.

## Test 1 — Infinite loop

```python
while True:
    pass
```

Expected:

```text
TIME_LIMIT
```

## Test 2 — Memory exhaustion

```python
x = bytearray(1024 * 1024 * 1024)
```

Expected:

```text
MEMORY_LIMIT
```

## Test 3 — Fork/process exhaustion

Attempt to create excessive child processes.

Expected: PID/resource limit stops it without affecting the worker host.

## Test 4 — Network access

```python
import socket

socket.create_connection(("example.com", 80), 2)
```

Expected: connection fails because participant networking is disabled.

## Test 5 — Filesystem escape

Try reading sensitive host paths such as:

```text
/etc/shadow
/proc/1/environ
/var/run/docker.sock
```

Expected: no host-sensitive access.

## Test 6 — Environment secret discovery

Try to enumerate environment variables.

Expected: worker/cloud secrets are not exposed to the sandbox.

## Test 7 — Symlink/path traversal

Attempt symlink traversal outside `/workspace`.

Expected: no host filesystem escape.

## Test 8 — Huge output

```python
while True:
    print("A" * 100000)
```

Expected: `OUTPUT_LIMIT`, process terminated, bounded memory/log usage.

## Test 9 — Crash/cleanup

Cause runtime failure and Docker-level failure paths.

Expected: container and workspace are cleaned up.

These tests should be run on a dedicated development/CI machine with the execution runtime isolated. Do not run untrusted test payloads on a personal host outside the intended sandbox.

---

# 21. Load Testing Plan

Do not claim scalability from architecture diagrams. Measure it.

Use a tool such as `k6` or `Locust` to generate concurrent API submissions.

## Test stages

### Stage A — API only

Measure:

```text
requests/sec
p50/p95/p99 latency
DB latency
connection pool saturation
Redis latency
```

### Stage B — realistic execution

Run real sandbox jobs with a controlled mix:

```text
60% quick accepted
20% wrong answer
10% compile error
5% timeout
5% runtime/memory failures
```

### Stage C — burst test

Send a sudden burst much larger than worker concurrency.

Verify:

- API remains responsive;
- queue grows within configured limits;
- workers remain bounded;
- DB connections remain bounded;
- backpressure activates before host exhaustion;
- final results remain correct.

### Stage D — worker-loss test

Kill a worker while jobs are running.

Expected:

```text
pending Redis jobs reclaimed
submission state remains consistent
no duplicate finalization corruption
```

## Metrics to report

```text
max accepted submissions/sec
completed submissions/sec
queue wait p95/p99
execution p50/p95/p99
API p95
DB CPU
worker CPU/RAM
peak concurrent sandboxes
failure rate
cleanup failure rate
cost per 1,000 submissions
```

---

# 22. Benchmark-Driven Concurrency Tuning

This is where the "optimized as fuck" requirement becomes measurable rather than vibes.

## Benchmark grid

For one worker node, benchmark:

```text
concurrency = 1
concurrency = 2
concurrency = 4
concurrency = 8
concurrency = 16
```

For each level record:

```text
throughput
median runtime
p95 queue wait
p95 execution time
CPU usage
RAM usage
sandbox startup time
cleanup failures
```

Stop increasing concurrency when:

```text
throughput stops scaling
OR
queue wait grows sharply
OR
CPU/RAM saturation becomes unsafe
```

Use the measured value as `MAX_CONCURRENT_EXECUTIONS` per worker.

---

# 23. Docker/Sandbox Performance Optimization

Do not optimize away security controls.

## Safe optimizations

- pre-pull images;
- keep worker nodes warm during the event;
- reuse worker hosts, not participant containers;
- use small runtime images;
- use local image cache;
- avoid shell processes where structured APIs work;
- avoid polling Docker state;
- wait for process/container completion;
- cap output at the source;
- short-circuit verdict evaluation when logically safe;
- keep temporary files on local ephemeral storage;
- remove the container in `finally`.

## Avoid

- privileged containers;
- sharing a persistent participant container between jobs;
- mounting host filesystem broadly;
- mounting docker.sock into participant sandboxes;
- disabling network controls for convenience;
- removing memory/PID/time limits to improve speed.

---

# 24. Database Performance Optimization Rules

These rules should be written into the engineering checklist and code review template.

### Rule 1 — One request, one pooled connection context

Do not open a database connection for every query.

### Rule 2 — Never hold a transaction during sandbox execution

Database transactions are for metadata mutation, not code execution.

### Rule 3 — Batch related reads

Do not query problem/language/test data in loops.

### Rule 4 — Use explicit column projections

Avoid `SELECT *` in hot paths.

### Rule 5 — Bulk-write per-test results

Use one transaction and bulk insert/update rather than one statement per test.

### Rule 6 — Keyset pagination

Use `(created_at, id)` cursors for large histories instead of deep offsets.

### Rule 7 — Connection budgeting

Model the total connection ceiling across all replicas:

```text
API replicas × API max pool
+
worker replicas × worker max pool
+
admin/migration connections
```

More DB connections are not automatically more throughput.

---

# 25. Caching Strategy

Cache only data with high reuse and low invalidation complexity.

Good candidates:

```text
language definitions
language-version metadata
runtime image mappings
problem configuration
static contest metadata
```

Avoid aggressive submission-result caching initially. A primary-key PostgreSQL lookup is already cheap, and stale status is worse than a tiny DB read.

For event operation, keep an in-process cache for immutable metadata only, with explicit invalidation on admin updates.

---

# 26. Cost Optimization Plan

Cost optimization should focus on eliminating unnecessary work rather than merely choosing the cheapest service.

## Local/development

Use one Docker Compose stack.

## Recruitment/demo deployment

Start with:

```text
1 API service with 2 replicas if required
1 managed PostgreSQL
1 Redis
1–2 execution nodes
1 object-storage bucket
```

## Scale-up path

```text
more API replicas
        |
queue depth increases
        |
autoscale workers
        |
worker nodes increase
```

Do not provision maximum capacity permanently for a bursty club event.

## Storage retention

Use short lifecycle policies:

```text
submission metadata     30–90 days
execution summaries     30–90 days
per-test compact result 30–90 days
source artifacts         7–30 days
verbose logs              1–7 days
sandbox files              minutes
```

Tune these to event requirements.

---

# 27. CI/CD Implementation

Pipeline stages:

```text
1. format/lint
2. type check
3. unit tests
4. API/integration tests
5. security sandbox tests
6. build API image
7. build worker image
8. build runtime image(s)
9. vulnerability scan
10. migration check
11. push immutable images
12. deploy
13. smoke test
```

## Image tagging

Use both:

```text
semantic/release tag for humans
immutable digest for execution correctness
```

The submission record/runtime configuration must reference the immutable digest.

## Deployment safety

- run migrations before enabling new code that requires them;
- use readiness probes;
- deploy API and workers separately if needed;
- support rollback to previous application/image versions;
- never silently switch runtime images under an active contest.

---

# 28. Infrastructure-as-Code Plan

Keep the Terraform layer thin.

Create modules/resources for:

```text
network
API compute/service
worker node pool
PostgreSQL
Redis
object storage
container registry
monitoring/alerts
IAM/service roles
```

Do not build a full Kubernetes cluster for the initial submission unless the club specifically requires Kubernetes experience.

The strongest DevOps story is:

```text
container-native application
+ reproducible infrastructure
+ autoscaled workers
+ immutable images
+ secure execution boundary
+ measured scaling
```

---

# 29. Minimal Smoke-Test Script

Create `scripts/smoke_test.py` that does the whole backend flow without any browser:

```text
1. GET /health/ready
2. GET /v1/languages
3. GET /v1/problems
4. POST /v1/submissions with a known-correct solution
5. wait for terminal state
6. GET /v1/submissions/{id}
7. assert verdict == ACCEPTED
8. submit known-wrong solution
9. assert verdict == WRONG_ANSWER
10. submit infinite-loop solution
11. assert verdict == TIME_LIMIT
```

This becomes the single command that demonstrates the backend to recruiters/judges:

```bash
python scripts/smoke_test.py
```

---

# 30. Recommended Makefile Commands

Expose a tiny developer interface:

```text
make install       # install dependencies
make up            # start local dependencies
make down          # stop local dependencies
make migrate       # run Alembic migrations
make seed          # seed demo data
make api           # start FastAPI
make worker        # start worker
make test          # all tests
make unit          # unit tests only
make integration   # integration tests
make security      # sandbox/security tests
make load          # load-test harness
make lint          # lint/format/type check
make smoke         # end-to-end backend smoke test
```

The goal is that a reviewer can clone the project and understand how to run it in under five minutes.

---

# 31. Implementation Order — Actual Coding Checklist

## Milestone 1 — Foundation

- [ ] Create repository structure.
- [ ] Add `pyproject.toml`.
- [ ] Add Docker Compose.
- [ ] Add FastAPI bootstrap.
- [ ] Add config/logging/metrics.
- [ ] Add health endpoints.
- [ ] Add Alembic.

## Milestone 2 — Database

- [ ] Implement all BCNF models and their candidate-key/unique constraints.
- [ ] Implement migration chain.
- [ ] Add indexes.
- [ ] Add repositories.
- [ ] Add DB integration tests.
- [ ] Add query-count test helpers.

## Milestone 3 — Storage + API

- [ ] Implement local/object storage abstraction.
- [ ] Implement source upload/storage.
- [ ] Implement submission validation.
- [ ] Implement submission creation.
- [ ] Implement status endpoint.
- [ ] Implement metadata endpoints.

## Milestone 4 — Queue

- [ ] Implement Redis Streams client.
- [ ] Create consumer group.
- [ ] Implement enqueue.
- [ ] Implement ACK.
- [ ] Implement pending-message inspection.
- [ ] Implement stale-job reclaim with `XAUTOCLAIM`.
- [ ] Add queue failure handling.

## Milestone 5 — Sandbox

- [ ] Implement `SandboxExecutor` protocol.
- [ ] Implement Docker executor.
- [ ] Implement unique workspace creation.
- [ ] Implement resource limits.
- [ ] Implement timeout/watchdog.
- [ ] Implement bounded output capture.
- [ ] Implement cleanup invariant.
- [ ] Build first runtime image.
- [ ] Pin image digest.

## Milestone 6 — Judge

- [ ] Implement execution request/result models.
- [ ] Implement compile stage.
- [ ] Implement execution stage.
- [ ] Implement output checker.
- [ ] Implement verdict mapping.
- [ ] Implement test-case batch retrieval.
- [ ] Implement bulk result persistence.
- [ ] Implement idempotent finalization.

## Milestone 7 — Worker Scaling

- [ ] Implement worker consumer loop.
- [ ] Add semaphore/bounded concurrency.
- [ ] Add per-worker resource budget.
- [ ] Add admission/backpressure policy.
- [ ] Add queue-age monitoring.
- [ ] Add recovery handling.

## Milestone 8 — Security + Reliability

- [ ] Add malicious-code security suite.
- [ ] Add worker-crash recovery test.
- [ ] Add duplicate-delivery test.
- [ ] Add cleanup-on-failure test.
- [ ] Add DB temporary-failure retry test.
- [ ] Add queue outage behavior test.

## Milestone 9 — Performance

- [ ] Benchmark API.
- [ ] Benchmark DB queries.
- [ ] Verify no N+1 queries.
- [ ] Benchmark container startup.
- [ ] Benchmark worker concurrency.
- [ ] Run burst load test.
- [ ] Record p50/p95/p99 metrics.
- [ ] Estimate cost per 1,000 submissions.

## Milestone 10 — Deployment

- [ ] Build API image.
- [ ] Build worker image.
- [ ] Build runtime image.
- [ ] Scan images.
- [ ] Add Terraform.
- [ ] Configure managed services.
- [ ] Add autoscaling.
- [ ] Add alerts.
- [ ] Add deployment smoke test.

---

# 32. Backend Acceptance Gate

Do not call the backend "done" until all of these are true.

## Correctness

- [ ] Known-correct code gets `ACCEPTED`.
- [ ] Wrong output gets `WRONG_ANSWER`.
- [ ] Compiler failure gets `COMPILE_ERROR`.
- [ ] Infinite loop gets `TIME_LIMIT`.
- [ ] Memory abuse gets `MEMORY_LIMIT`.
- [ ] Runtime crash gets `RUNTIME_ERROR`.

## Security

- [ ] Participant code has no network.
- [ ] Participant code cannot access host files.
- [ ] Participant code cannot access Docker socket.
- [ ] Participant code is non-root.
- [ ] Capabilities are dropped.
- [ ] CPU/memory/PID/time/output limits are enforced.
- [ ] Sandbox is deleted after execution.

## Performance

- [ ] API acknowledgement does not wait for execution.
- [ ] Status lookup is one indexed query.
- [ ] Test cases are batch-loaded.
- [ ] Per-test results are bulk-written.
- [ ] No Docker status polling loop exists.
- [ ] Images are pre-pulled/cached.
- [ ] Worker concurrency is bounded.
- [ ] DB connections are bounded.

## Scalability

- [ ] API can scale horizontally.
- [ ] Workers can scale independently.
- [ ] Queue depth/age is observable.
- [ ] Backpressure exists.
- [ ] Worker crashes do not permanently lose jobs.
- [ ] Duplicate delivery cannot corrupt final state.

## Cost

- [ ] No unnecessary managed services.
- [ ] No per-request image pull.
- [ ] Large logs are not stored in PostgreSQL.
- [ ] Temporary artifacts expire.
- [ ] Worker capacity autoscaling is configured for the event shape.

## Reproducibility

- [ ] Runtime image is pinned by digest.
- [ ] Database schema is migration-controlled.
- [ ] Infrastructure is code.
- [ ] Environment variables/secrets are externalized.
- [ ] A fresh machine can run the project from the documented commands.

---

# 33. Demo Flow for the GDG Recruitment Review

Do not spend the demo building UI. Show the backend like a platform engineer.

### Demo 1 — Architecture

Show the architecture diagram and explain:

```text
API != execution
DB = truth
Redis = work queue
worker = scheduler/executor
Docker = trust boundary
object storage = large blobs
```

### Demo 2 — Submit without frontend

Run:

```bash
make smoke
```

or show a `curl` request.

### Demo 3 — Watch queue/worker

Show:

```bash
redis-cli XINFO GROUPS rre:submissions
```

and worker logs.

### Demo 4 — Prove security

Run the infinite-loop/network/memory tests and show the correct verdicts.

### Demo 5 — Prove no N+1

Show the query-count test and the `EXPLAIN (ANALYZE, BUFFERS)` output.

### Demo 6 — Prove scaling

Run a burst benchmark and show:

```text
queue depth
worker concurrency
throughput
p95 queue wait
p95 execution time
```

### Demo 7 — Prove cost awareness

Explain why the first deployment uses:

```text
FastAPI + PostgreSQL + Redis + worker nodes + object storage
```

instead of immediately adding Kafka/Kubernetes/service mesh/multiple databases.

---

# 34. What NOT to Build Yet

To stay focused and finish faster:

- [ ] Full frontend/IDE.
- [ ] WebSockets/SSE before baseline API works.
- [ ] Kubernetes cluster.
- [ ] Kafka.
- [ ] Multi-region deployment.
- [ ] MicroVM sandbox before Docker baseline is measured.
- [ ] Custom checker framework for every possible problem type.
- [ ] Complex analytics dashboard.
- [ ] Multi-tenant organization model.

These are extension points, not blockers for the first competition-ready release.

---

# 35. Final Recommended Build Path

The fastest high-quality path is:

```text
DAY 1 / FOUNDATION
  |
  +-- FastAPI
  +-- PostgreSQL
  +-- Redis
  +-- Compose
  +-- Alembic
  +-- basic API

DAY 2 / CORE EXECUTION
  |
  +-- queue consumer
  +-- worker pool
  +-- Docker sandbox
  +-- Python runtime image
  +-- compile/execute/check
  +-- finalization

DAY 3 / HARDENING
  |
  +-- security suite
  +-- retries/idempotency
  +-- query-count tests
  +-- output/time/memory limits
  +-- cleanup guarantees

DAY 4 / PERFORMANCE + DEVOPS
  |
  +-- load tests
  +-- concurrency tuning
  +-- metrics
  +-- immutable images
  +-- Terraform/deployment
  +-- cost calculation

DAY 5 / RECRUITMENT POLISH
  |
  +-- smoke test
  +-- README
  +-- architecture screenshots/diagrams
  +-- benchmark evidence
  +-- security demo
  +-- failure demo
```

The day labels are a planning heuristic, not a requirement. Prioritize the vertical slice and acceptance gates over adding more features.

---

# 36. Final Engineering Rules

These are the rules to keep visible during implementation:

```text
1. Never execute untrusted code in the API process.
2. Never trust participant-controlled paths/commands.
3. Never run participant containers privileged.
4. Never mount docker.sock into participant sandboxes.
5. Never give participant containers network access by default.
6. Never hold a DB transaction while code is executing.
7. Never query once per test case.
8. Never poll Docker state in a tight loop.
9. Never pull runtime images for every submission.
10. Never put large source/log payloads in Redis.
11. Never treat Redis as durable business truth.
12. Never allow unbounded worker concurrency.
13. Never retry deterministic participant failures.
14. Never let stale workers overwrite a finalized submission.
15. Never call the system scalable without load-test evidence.
16. Never add infrastructure just because it looks impressive.
17. Optimize measured bottlenecks, not imagined ones.
```

---

# 37. The Backend Testing Story in One Sentence

The backend is considered independently testable when a fresh machine can run `make up && make migrate && make seed && make smoke`, execute real untrusted programs through the API/queue/worker/Docker path, verify security limits, inspect metrics, and prove query counts and scaling behavior — with zero frontend code required.

---

## Related Design Documents

- `prd.md`
- `architecture.md`
- `backend_structure.md`
- `database_structure.md`

---

# 33. Scalability and Code-Quality Enforcement Plan

This section turns the architectural principles into implementation gates. A feature is not complete merely because it works locally; it must also meet the scalability, database, security and maintainability rules defined by the project.

## 33.1 Database implementation gates

For every repository query:

- document the access pattern;
- identify the expected index;
- use explicit projections instead of `SELECT *`;
- check that the query cannot create an N+1 pattern;
- add an integration test with a query-count assertion for hot paths.

For every new index:

1. document the query it accelerates;
2. check column selectivity and ordering;
3. estimate write/storage overhead;
4. verify with `EXPLAIN (ANALYZE, BUFFERS)`;
5. avoid duplicate or overlapping indexes.

## 33.2 Pagination implementation

Implement cursor pagination before building any large history/operator list endpoint.

Required shape:

```text
GET /v1/submissions?limit=50&cursor=<opaque>
```

Backend behavior:

1. validate/decode the cursor;
2. enforce tenant/user authorization;
3. run keyset query using the matching composite index;
4. return at most the configured maximum page size;
5. generate a new opaque cursor only when another page exists.

Do not implement large submission history using `OFFSET`.

## 33.3 Query-count regression tests

Add a test helper such as:

```python
async with assert_query_count(max_queries=4):
    context = await worker.load_execution_context(submission_id)
```

Use it on:

- submission status;
- user submission history;
- worker execution context loading;
- test-case batch loading;
- finalization.

The test should fail when a developer accidentally introduces lazy-loading or an additional loop query.

## 33.4 Performance test matrix

Create repeatable scenarios:

| Scenario | Measure |
|---|---|
| 1 submission | baseline end-to-end latency |
| 10 concurrent | worker saturation behavior |
| 100 concurrent | queueing/backpressure |
| 1,000 queued | queue recovery and worker throughput |
| 1,000 test cases | batch DB access and memory usage |
| 10,000 submission history | cursor pagination latency |
| worker restart mid-job | retry/idempotency |
| API restart | stateless recovery |
| DB slowdown | timeout/backpressure behavior |

Record p50/p95/p99, throughput and resource usage rather than only average latency.

## 33.5 Capacity benchmarking

Determine worker concurrency empirically.

Start with a conservative concurrency value and increase it while measuring:

```text
CPU utilization
memory pressure
sandbox startup
queue wait
submission throughput
failure rate
host responsiveness
```

Stop increasing concurrency when throughput stops improving or resource contention begins to raise tail latency/failure rates.

## 33.6 Cost benchmarking

Measure approximate cost per 1,000 submissions by including:

- API compute;
- worker compute;
- PostgreSQL;
- Redis;
- object storage;
- container registry/storage;
- observability.

Use this measurement to choose worker size and autoscaling thresholds.

The goal is not the absolute minimum monthly bill. The goal is the lowest cost that meets the measured event SLO and security requirements.

## 33.7 Definition of done for backend features

A backend feature is complete only when:

- API contract exists;
- input validation exists;
- authorization rules exist;
- repository/query path exists;
- indexes are reviewed;
- pagination is defined for collection endpoints;
- unit tests exist;
- integration tests exist where dependencies are involved;
- security implications are tested;
- observability exists for important failure/latency paths;
- documentation is updated;
- formatting/lint/type checks pass;
- no secrets or unsafe shell execution are introduced.

## 33.8 Recommended implementation order after bootstrap

```text
1. Config + health
2. BCNF schema + Alembic
3. Repository layer + query tests
4. API validation/auth
5. Redis Streams producer
6. Worker consumer + bounded semaphore
7. Sandbox executor
8. Judge/checker
9. Result finalization
10. Keyset pagination
11. Observability
12. Security tests
13. Load tests
14. Cost benchmarks
15. Deployment automation
```

Do not build frontend work into these phases. The backend must be fully testable through HTTP, CLI scripts and automated tests without a UI.

## 33.9 Backend-only verification commands

The project should provide reproducible commands such as:

```bash
make up
make migrate
make seed
make lint
make typecheck
make test
make integration
make security
make load
make smoke
```

At minimum, `make smoke` should:

1. create/submit a known-correct program;
2. receive `202 Accepted` and a submission ID;
3. wait for completion outside the API process;
4. query the status endpoint;
5. assert the expected verdict;
6. assert the worker/container was cleaned up.

The same flow must be possible with `curl` so the backend can be demonstrated before any frontend exists.
