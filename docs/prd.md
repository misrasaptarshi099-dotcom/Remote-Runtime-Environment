# PRD — Remote Runtime Environment (RRE)

**Project:** GDG VIT Chennai Speed-Coding Event  
**Version:** 1.0  
**Status:** Recruitment Submission Design  
**Primary Goal:** Build a secure, deterministic, highly scalable and cost-efficient remote code execution platform.

## 1. Product Summary

The Remote Runtime Environment (RRE) accepts participant source code, compiles it when required, executes it inside an isolated sandbox, evaluates the result against predefined test cases, records execution metrics, and returns a deterministic verdict.

The design prioritizes:

- Strong isolation between untrusted participant code and the host/control plane.
- Deterministic execution so the same submission receives the same result under equivalent inputs.
- Bounded concurrency so traffic spikes cannot exhaust CPU, memory, process IDs, or the Docker daemon.
- Fast request handling by keeping the API stateless and moving execution to asynchronous workers.
- Cost efficiency through autoscaling, pre-pulled language images, short-lived workers, and object storage for large artifacts.
- Operational simplicity: one API service, one queue, one relational database, object storage, and an execution worker pool.
- No N+1-style infrastructure behavior: no polling loops, no per-test-case database round trips, and no unnecessary Docker API chatter.

## 2. Problem Statement

A speed-coding event needs to execute potentially hostile, resource-intensive participant programs. The platform must support bursts of submissions without allowing a malicious or buggy program to:

1. access the host filesystem;
2. reach the private network or metadata endpoints;
3. consume unlimited CPU or memory;
4. fork indefinitely;
5. run forever;
6. keep resources alive after completion;
7. influence another participant's execution;
8. make execution results inconsistent across equivalent submissions.

A naive implementation that launches containers directly from the HTTP request path will become fragile under load. RRE therefore separates admission, scheduling, execution, and result persistence.

## 3. Goals

### Functional goals

- Accept source-code submissions through an authenticated API.
- Support at least one language initially; make language support configuration-driven.
- Compile source code inside the sandbox when compilation is required.
- Execute code against a fixed set of test cases.
- Enforce CPU, memory, process, filesystem, network, and wall-clock limits.
- Capture stdout, stderr, exit code, termination reason, CPU time and peak memory where available.
- Produce a stable verdict such as `ACCEPTED`, `WRONG_ANSWER`, `COMPILE_ERROR`, `RUNTIME_ERROR`, `TIME_LIMIT`, `MEMORY_LIMIT`, or `SYSTEM_ERROR`.
- Expose submission status and result through an API.
- Preserve enough metadata for audit/debugging without storing excessive transient data in PostgreSQL.

### Non-functional goals

- Horizontal scalability for API and worker nodes.
- Backpressure under bursts.
- No unbounded queues or worker creation.
- Fast median API latency for submission acknowledgement.
- Deterministic evaluation.
- Secure-by-default execution.
- Reproducible deployment through container images and infrastructure-as-code.
- Low idle cost and pay-for-use compute where supported.

## 4. Non-Goals

- Building a full online IDE.
- Interactive terminal sessions.
- Persistent participant containers.
- Arbitrary internet access from submitted programs.
- Running privileged containers.
- Supporting every programming language on day one.
- Storing every stdout/stderr byte permanently in PostgreSQL.

## 5. Primary Users

### Participant

Submits source code and receives a submission ID followed by a verdict.

### Event Operator

Creates problems, test cases and language configurations and monitors aggregate execution health.

### Backend/Platform Operator

Manages workers, limits, images, observability and deployment configuration.

## 6. User Stories

### Participant

- As a participant, I can submit code for a problem and immediately receive a submission ID.
- As a participant, I can query the status of my submission.
- As a participant, I receive a deterministic verdict and execution metrics.

### Operator

- As an operator, I can configure time and memory limits per problem/language.
- As an operator, I can define public and hidden test cases.
- As an operator, I can inspect aggregate failures without exposing hidden test data.

### Platform operator

- As a platform operator, I can scale execution workers independently of API traffic.
- As a platform operator, I can reject or shed excess work before the host becomes unhealthy.
- As a platform operator, I can reproduce the exact runtime using an immutable image digest.

## 7. Proposed Architecture

```mermaid
flowchart LR
    C[Participant] -->|HTTPS| API[FastAPI API]
    API -->|1 insert / transaction| DB[(PostgreSQL)]
    API -->|enqueue job| Q[(Redis Queue)]
    API -->|202 + submission_id| C

    Q --> W[Execution Worker Pool]
    W -->|read source/test metadata| DB
    W -->|source/artifacts| OBJ[(Object Storage)]
    W --> S[Sandbox Runtime]
    S -->|compile + execute| W
    W -->|1 result transaction| DB
    W -->|large logs/artifacts| OBJ

    O[Operator] --> API
    OBS[Metrics / Logs / Traces] --- API
    OBS --- W
```

## 8. Core Workflow

### Submission path

1. Client sends source code, problem ID and language ID.
2. API validates request size, authentication, language and problem availability.
3. API creates one `submission` row with `QUEUED` status.
4. API enqueues one job containing only the submission ID and immutable version information.
5. API returns `202 Accepted` with the submission ID.

### Execution path

1. Worker claims a queue job.
2. Worker loads all required metadata in bounded queries.
3. Worker resolves the immutable language runtime image.
4. Worker prepares an isolated temporary workspace.
5. Worker starts a sandbox with hard limits and no network.
6. Compile step runs when required.
7. Execution step runs against test cases.
8. Worker evaluates output using deterministic comparison rules.
9. Worker stores one final status update plus compact metrics.
10. Worker removes the sandbox and temporary files.

### Result path

The client calls `GET /submissions/{id}`. The API performs a single indexed lookup and returns the complete current result. For a high-throughput event, SSE/WebSocket notification can be added later so clients do not poll aggressively.

## 9. Security Requirements

The sandbox is the trust boundary.

### Container/process controls

- Run as a non-root UID.
- Drop Linux capabilities.
- Use a read-only root filesystem where possible.
- Mount only an ephemeral writable workspace.
- Disable networking (`network none`) unless a future language explicitly requires it.
- Set CPU quota.
- Set memory and swap policy deliberately.
- Set PID limit to mitigate fork bombs.
- Set wall-clock timeout outside and inside the runtime.
- Apply filesystem size limits for writable storage.
- Reject oversized source submissions before execution.
- Never pass unsanitized participant input to a shell command.
- Never expose cloud credentials, host mounts or container runtime sockets to the sandbox.
- Never mount `/var/run/docker.sock` into participant containers.

### Defense in depth

The architecture assumes container isolation can fail. The production deployment should therefore add a dedicated execution node pool, a restrictive instance role, egress filtering, host hardening and runtime policy enforcement. For a higher-assurance deployment, a microVM or stronger sandbox runtime can replace the container isolation layer without changing the API contract.

## 10. Determinism Requirements

- Pin runtime images by digest rather than mutable tags.
- Pin compiler/interpreter versions.
- Provide fixed stdin inputs.
- Disable network access.
- Avoid wall-clock dependent tests.
- Avoid random seeds unless the seed is fixed by the runner.
- Define a stable output normalization policy.
- Record runtime version and limit configuration used for every execution.

## 11. Performance and Optimization Requirements

### API

- Async FastAPI handlers.
- Connection pooling for PostgreSQL.
- Strict request-size limits.
- O(1) indexed lookup for submission status.
- No database query per response field.
- Avoid synchronous Docker API calls on the request path.

### Queue

- Queue payload contains IDs, not complete source code or test data.
- Bounded worker concurrency.
- Visibility/ack timeout longer than expected execution time plus cleanup margin.
- Dead-letter/retry policy for infrastructure failures only.
- Do not retry deterministic participant failures.

### Database

- PostgreSQL for durable metadata and results.
- Composite/indexed access paths based on actual API patterns.
- One insert for admission and one atomic completion update for normal jobs.
- Bulk load test cases for one execution instead of one query per test case.
- Avoid `SELECT *`.
- Keep large logs out of hot relational tables.

### Docker/runtime

- Pre-pull immutable language images on workers.
- Cache images locally.
- Use a warm bounded worker pool rather than pulling/starting heavyweight environments per request.
- Avoid status polling; wait on process/container completion.
- Reuse worker nodes, not participant containers.
- Destroy the sandbox after every job.

## 12. Scalability Strategy

The key scaling unit is the execution worker, not the API request.

```text
Internet traffic
      |
      v
  Load Balancer
      |
      v
 Stateless API  x N
      |
      v
   Redis Queue  -----> Queue depth metric
      |
      v
 Execution Workers x K
      |
      v
 Ephemeral sandboxes
```

API instances can scale independently from workers. Worker concurrency is capped by the CPU and memory budget of each execution node.

### Backpressure

When queue depth or worker capacity reaches an operating limit, the API should reject new work with `429`/`503` rather than allowing unbounded queue growth.

### Horizontal scaling

- API: scale on requests/second and latency.
- Workers: scale on queue depth plus CPU utilization.
- PostgreSQL: scale vertically first; add read replicas only if read volume justifies them.
- Redis: keep it dedicated to queueing/short-lived state; avoid turning it into the system of record.
- Object storage: use it for large artifacts and logs because it scales independently.

## 13. Cost Strategy

The cheapest design is not the one with the fewest components; it is the one that avoids paying for unnecessary work.

### Cost controls

- Use stateless API instances that can scale to near-zero/low floor where the platform supports it.
- Use small worker nodes first and benchmark before scaling vertically.
- Keep worker concurrency lower than physical resource capacity to preserve headroom.
- Pre-pull images rather than repeatedly downloading them.
- Store only metadata in PostgreSQL; move large artifacts to object storage with lifecycle expiration.
- Use short retention for temporary execution logs.
- Prefer one regional deployment for a club event unless multi-region resilience is explicitly required.
- Do not introduce Kafka, Kubernetes, service meshes or multiple databases unless load justifies them.
- Use autoscaled worker nodes/instances for the bursty event workload.

## 14. Reliability and Failure Handling

| Failure | Expected behavior |
|---|---|
| Compile error | Mark `COMPILE_ERROR`; do not retry |
| Wrong answer | Mark `WRONG_ANSWER`; do not retry |
| Time limit | Kill sandbox; mark `TIME_LIMIT` |
| Memory limit | Kill sandbox; mark `MEMORY_LIMIT` |
| Runtime crash | Mark `RUNTIME_ERROR` |
| Worker crash | Queue job becomes visible again and can be retried |
| DB temporary failure | Retry transaction with bounded exponential backoff |
| Queue unavailable | Reject admission rather than accepting work that cannot be scheduled |
| Host resource exhaustion | Stop admitting jobs on that worker and alert |

Retries must be idempotent. The database update should use a state transition guard so a late worker cannot overwrite a final result.

## 15. Observability

Required metrics:

- submission acceptance rate;
- queue depth;
- queue wait time;
- execution duration p50/p95/p99;
- compile duration;
- timeout rate;
- memory-limit rate;
- worker utilization;
- sandbox cleanup failures;
- DB query latency;
- DB connection pool saturation;
- API error rate.

Every execution should carry a correlation ID. Logs should be structured JSON.

## 16. API Contract (Initial)

### `POST /v1/submissions`

Request:

```json
{
  "problem_id": 42,
  "language_id": 1,
  "source_code": "print(input())"
}
```

Response: `202 Accepted`

```json
{
  "submission_id": "01J...",
  "status": "QUEUED"
}
```

### `GET /v1/submissions/{submission_id}`

Response:

```json
{
  "submission_id": "01J...",
  "status": "ACCEPTED",
  "verdict": "ACCEPTED",
  "execution_time_ms": 41,
  "memory_kb": 9216,
  "completed_at": "2026-08-27T17:00:00Z"
}
```

## 17. Acceptance Criteria

- Untrusted code cannot access the network.
- Untrusted code cannot write outside its temporary workspace.
- A submission exceeding its CPU/time/memory/PID budget is terminated.
- A worker crash does not permanently lose a queued job.
- API latency remains independent of execution duration.
- Duplicate completion events do not corrupt the final state.
- Status lookup uses one indexed database read.
- A normal execution does not perform one DB query per test case.
- Language images are immutable and reproducible.
- Deployment can be reproduced from version-controlled configuration.
- Architecture can increase throughput by adding workers rather than rewriting the API.

## 18. Future Extensions

- SSE/WebSocket result notifications.
- Per-problem custom checkers.
- Multi-language image pools.
- Dedicated autoscaling worker pools per language.
- Stronger sandboxing using microVMs.
- Judge analytics and per-test performance reports.

## 19. Key Design Decision

**Use a stateless API + durable PostgreSQL metadata + Redis queue + bounded execution workers + isolated ephemeral sandbox.**

This is intentionally boring infrastructure. For a recruitment project, boring is good: it is easy to explain, secure, test, scale and operate without burning money on unnecessary distributed-system theater.

---

# 20. Scalability, Performance and Code-Quality Requirements

The implementation must treat scalability as a first-class product requirement, not a later optimization pass.

## 20.1 Database access rules

- Every hot API path must have an explicitly documented query pattern.
- Status lookup by submission ID must be a single indexed primary-key lookup.
- Participant submission history must use keyset/cursor pagination; do not use unbounded `OFFSET` pagination on large datasets.
- List endpoints must always enforce a maximum page size and return a cursor for the next page.
- Queries must select only the columns required by the endpoint.
- Avoid ORM lazy loading in loops; use explicit joins/eager loading or bounded follow-up queries.
- Test-case retrieval must be one indexed batch query per execution context, not one query per test case.
- Per-test result persistence must use one transaction and bulk insert/upsert where practical.
- Indexes must be justified by a real read/write pattern. Do not add indexes indiscriminately because every index increases write, storage and vacuum cost.
- Composite indexes must match the leading predicates and ordering used by the query.
- Use `EXPLAIN (ANALYZE, BUFFERS)` for critical queries before calling them optimized.

## 20.2 Concurrency and backpressure

- API concurrency must be independent from execution concurrency.
- Execution concurrency must be explicitly bounded per worker node using CPU and memory budgets.
- Never create an unbounded number of tasks/containers from a single request burst.
- The API must apply admission control before inserting unlimited jobs into the queue.
- Queue depth and queue age must be observable and usable for autoscaling.
- When capacity is exhausted, fail fast with a documented `429`/`503` policy instead of allowing the system to melt slowly.

## 20.3 Caching

Cache only immutable or safely cacheable metadata such as language definitions, runtime image mappings and problem configuration.

Do not cache submission status aggressively merely to remove a cheap primary-key lookup. Cache invalidation complexity must not exceed the performance benefit.

## 20.4 Connection and resource budgets

- PostgreSQL connections must come from bounded pools.
- Total connections across API replicas, workers, migrations and administrative clients must stay below the database's safe capacity.
- Redis connections must be reused; do not connect/disconnect for every job.
- HTTP/object-storage clients must use connection pooling/keep-alive where supported.
- Temporary filesystem usage must have explicit limits and cleanup guarantees.

## 20.5 API quality

- Use typed request/response schemas.
- Keep handlers thin; business logic belongs in services.
- Keep database access in repositories/data-access modules.
- Avoid hidden background tasks inside request handlers.
- Do not perform long-running compilation or execution on the HTTP request path.
- Return `202 Accepted` for asynchronous submission execution.
- Apply request size limits, rate limits and timeouts.

## 20.6 Observability-driven optimization

The system must measure before and after optimization. At minimum track:

- API p50/p95/p99 latency;
- queue wait p50/p95/p99;
- execution p50/p95/p99;
- submissions/sec;
- worker CPU and memory utilization;
- database query latency and connection-pool saturation;
- Redis queue depth and consumer lag;
- sandbox startup time;
- cleanup failures;
- cost per 1,000 submissions.

No performance claim should be presented as a guarantee without benchmark evidence.

## 20.7 Cost discipline

- Prefer horizontal worker scaling over permanently oversized workers.
- Pre-pull and reuse immutable runtime images.
- Store only compact metadata in PostgreSQL; place large logs/artifacts in object storage with lifecycle expiration.
- Avoid always-on infrastructure that is not required for the event.
- Start with the smallest architecture that meets measured load; add Kubernetes, Kafka, replicas or additional services only when measurements justify them.
