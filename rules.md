# Agent Rules — Remote Runtime Environment (RRE)

## 0. Purpose

This file is the operating contract for any coding agent working on the Remote Runtime Environment (RRE) backend.

The agent must optimize for, in this order:

1. Security of the host/control plane.
2. Correctness and deterministic judging.
3. Data integrity and reliability.
4. Performance and scalability.
5. Cost efficiency.
6. Maintainability and developer experience.

Do not sacrifice a higher-priority property for a lower-priority one without explicit human approval.

The system executes untrusted participant code. Treat every submission, filename, argument, environment value, request field, archive, and artifact as hostile input unless proven otherwise.

---

## 1. Source of Truth and Existing Design

Before changing architecture, database design, queue behavior, sandbox behavior, or deployment topology, inspect the existing project documentation and implementation.

The primary design documents are:

- `prd.md` — product requirements and acceptance criteria.
- `architecture.md` — system architecture, scaling, security, reliability, and deployment decisions.
- `backend_structure.md` — backend module boundaries and implementation structure.
- `database_structure.md` — BCNF database design, indexes, query patterns, and migration strategy.
- `implementation_plan.md` — ordered implementation and verification plan.

Do not casually contradict these documents.

If implementation and documentation disagree:

1. Identify the inconsistency.
2. Verify the actual runtime behavior.
3. Prefer the safer/correct behavior.
4. Update documentation when the design intentionally changes.
5. Never silently introduce architectural drift.

Do not invent infrastructure merely because it is fashionable. Kubernetes, Kafka, service meshes, extra databases, microservices, and other heavy infrastructure require a demonstrated need.

---

## 2. Scope: Backend First

The current implementation scope is backend-first.

Do not spend meaningful engineering time on frontend/UI work unless explicitly requested.

Backend priorities:

- API contracts.
- PostgreSQL schema and migrations.
- Redis queueing.
- Worker execution.
- Docker sandboxing.
- Deterministic judging.
- Resource controls.
- Reliability and retries.
- Observability.
- Testing.
- CI/CD and infrastructure.
- Performance and cost measurement.

A minimal frontend may consume the finished API later; it must not drive backend architecture prematurely.

---

## 3. Git and Repository Safety — HARD RULES

### Absolute prohibition

**NEVER push anything to GitHub or any remote repository unless the human explicitly gives permission in the current task/conversation.**

Until permission is explicitly granted:

- Do not `git push`.
- Do not create a remote PR.
- Do not force-push.
- Do not push to `main`, `master`, `develop`, release branches, or any other remote branch.
- Do not modify repository hooks/configuration to bypass review.
- Do not rewrite shared remote history.

### Commit rule

Do not create commits without explicit permission to commit.

Local working-tree changes are allowed when implementing a task, but they must remain uncommitted until permission is granted.

### Branch/PR workflow after permission

When the human explicitly authorizes the Git operation, use this sequence:

1. Verify the current branch and working tree.
2. Update from the appropriate base branch without overwriting unrelated work.
3. Create a **new task branch**.
4. Review the complete diff.
5. Run the required tests/checks.
6. Create the commit(s).
7. Push **only the new task branch**.
8. Create a Pull Request targeting the agreed base branch.
9. Report the branch name, commit(s), checks run, and PR URL.

Never push directly to the protected/default branch.

### Important sequencing note

A PR cannot normally exist on a remote branch before that branch is pushed. Therefore, interpret “commit and push to a new branch after creating a PR” as:

**permission → create branch → commit → push branch → create PR → wait for review/merge**.

Do not merge the PR unless separately authorized.

### Commit hygiene

Commits should be:

- small enough to review;
- logically grouped;
- descriptive;
- free of secrets;
- free of generated junk unless intentionally versioned.

Never commit:

- `.env` files containing secrets;
- API keys/tokens/passwords;
- private keys/certificates;
- cloud credentials;
- Docker socket credentials;
- database dumps containing sensitive data;
- participant secrets;
- local test artifacts unless explicitly required.

Use `.gitignore` and secret scanning where appropriate.

---

## 4. Security: Treat the Sandbox as a Hostile Boundary

Participant code is untrusted.

Never execute participant code inside:

- the FastAPI process;
- the worker's host environment;
- the database container;
- the Redis container;
- an administrator shell;
- any privileged container.

Execution must occur inside a disposable sandbox with defense in depth.

### Mandatory sandbox controls

Where supported by the runtime, use:

- non-root UID/GID;
- dropped Linux capabilities;
- no privileged mode;
- no host PID namespace;
- no host IPC namespace;
- no host network namespace;
- `network=none` for participant execution;
- read-only root filesystem;
- only an explicitly created ephemeral writable workspace;
- bounded CPU quota;
- bounded memory;
- bounded PIDs/process count;
- bounded writable filesystem capacity;
- wall-clock timeout;
- output-size limit;
- syscall/runtime restrictions where available;
- automatic cleanup in `finally` paths;
- immutable runtime image digest.

Never expose:

- `/var/run/docker.sock` to participant containers;
- host filesystem mounts;
- cloud instance metadata endpoints;
- cloud credentials;
- CI credentials;
- application secrets;
- database credentials;
- Redis credentials;
- internal service tokens.

Do not allow arbitrary egress from participant code.

If stronger isolation becomes necessary, keep the sandbox behind the `SandboxExecutor` abstraction so Docker can be replaced by a stronger runtime such as a microVM without rewriting business logic.

---

## 5. Input Validation and Command Injection

All external input is untrusted.

Validate at the API boundary using typed schemas and explicit constraints.

Reject invalid input before it reaches the worker or sandbox.

Never build shell commands by string interpolation.

Bad:

```python
os.system(f"python {user_filename}")
```

Good:

```python
subprocess.run(
    ["python", "/workspace/main.py"],
    check=False,
)
```

Prefer structured Docker SDK arguments instead of shelling out to `docker`.

Never allow participant-controlled strings to become:

- command fragments;
- image names;
- host paths;
- environment-variable names;
- Docker flags;
- SQL fragments;
- Redis commands;
- cloud-resource identifiers without validation.

Use allowlists for supported languages, versions, execution modes, and checker types.

---

## 6. Deterministic Execution

The same submission, runtime, limits, and test inputs should produce the same verdict under equivalent conditions.

Use:

- immutable image digests;
- pinned compiler/interpreter versions;
- fixed test inputs;
- fixed random seeds when randomness is permitted;
- disabled network access;
- explicit output-normalization rules;
- stable checker versions;
- recorded runtime configuration;
- stable verdict mapping.

Avoid wall-clock-dependent behavior where possible.

Record enough execution metadata to reproduce a result.

Never silently change a runtime image while keeping the same logical runtime version.

---

## 7. API Rules

The API must remain stateless and must not execute participant code.

### Submission endpoint

`POST /v1/submissions` should:

1. authenticate/authorize;
2. validate request size and fields;
3. verify problem/language availability using efficient access patterns;
4. persist the queued submission;
5. enqueue a small job payload;
6. return `202 Accepted` with the submission ID.

Do not block the HTTP request on compilation or execution.

### Status endpoint

`GET /v1/submissions/{id}` must use an indexed lookup and return the required result in a bounded number of database operations.

Do not:

- query once per field;
- query once per related object in a loop;
- execute Docker operations;
- poll the worker.

### Health endpoints

Provide separate liveness and readiness checks.

A sandbox execution must never be used as an API liveness check.

---

## 8. Database Rules — BCNF and Performance

The durable relational schema must remain in **BCNF** unless a deliberate, documented exception is approved.

Every new relation must be checked for:

- candidate keys;
- functional dependencies;
- determinant/superkey requirements;
- update anomalies;
- unnecessary duplication;
- foreign-key integrity.

Do not add convenience fields that duplicate facts already represented elsewhere without a strong, documented reason.

### Query discipline

Avoid N+1 behavior at all layers.

Never do:

```text
load N submissions
for each submission:
    load problem
    load language
```

Instead use:

- joins;
- explicit eager loading;
- bounded batch queries;
- bulk inserts/updates.

For one execution, load required test cases in a bounded query/batch rather than one SQL query per test case.

### Hot-path rules

Normal submission admission should target:

- one short PostgreSQL transaction;
- one queue enqueue;
- one HTTP response.

Worker execution should target:

- one atomic claim;
- one bounded metadata read;
- one source retrieval;
- one test-case batch read;
- one sandbox execution sequence;
- one finalization transaction;
- one queue acknowledgement.

Do not keep a database transaction open while code executes.

Use short transactions and parameterized/prepared queries.

### ORM rules

Do not allow accidental lazy-loading in loops.

Any query-count regression should be detected by integration/performance tests.

Do not add an index for every column. Index actual access patterns.

For large participant histories, prefer keyset pagination over large `OFFSET` values.

### Large data

Keep large stdout/stderr, binaries, archives, and verbose logs out of hot PostgreSQL tables.

Use object storage for large artifacts and short lifecycle policies for temporary data.

---

## 9. Queue Rules

Redis is a scheduling mechanism, not the durable system of record.

Queue payloads must be small.

Preferred payload shape:

```json
{
  "submission_id": "...",
  "attempt": 1
}
```

Do not send:

- full source code;
- full test data;
- full logs;
- compiled binaries.

Implement:

- bounded worker concurrency;
- retry limits;
- visibility/acknowledgement semantics appropriate to the queue implementation;
- recovery for abandoned jobs;
- dead-letter handling for repeated infrastructure failures;
- idempotent processing.

Do not retry deterministic participant failures such as wrong answer or compile error.

Retry transient infrastructure failures only.

Backpressure must exist. When the queue or execution capacity is saturated, reject or shed work rather than allowing unlimited growth.

---

## 10. Worker Concurrency and Resource Management

Never create an unbounded number of execution tasks.

Bad:

```python
await asyncio.gather(*(run_job(job) for job in jobs))
```

Use bounded concurrency:

```python
semaphore = asyncio.Semaphore(MAX_CONCURRENT_EXECUTIONS)


async def run_bounded(job):
    async with semaphore:
        return await run_job(job)
```

Concurrency must be based on measured CPU and memory capacity.

Do not assume that “more concurrency = more throughput”.

Keep headroom for:

- the worker process;
- Docker/runtime overhead;
- the OS;
- monitoring;
- cleanup;
- queue/DB operations.

Never run an untrusted program without a hard timeout.

Never rely on a single in-process watchdog; use layered timeout enforcement where practical.

---

## 11. Docker and Sandbox Execution Rules

Each participant submission gets a disposable execution environment.

The executor should:

1. create a unique temporary workspace;
2. write source with restrictive permissions;
3. resolve an immutable image;
4. apply all sandbox limits before execution;
5. start the container;
6. wait for completion rather than polling status repeatedly;
7. capture bounded stdout/stderr;
8. capture exit code and timing information;
9. detect timeout/resource violations;
10. terminate/kill on timeout when necessary;
11. remove the container;
12. remove the workspace.

Every execution path must converge on cleanup.

Use a `finally` block or equivalent guaranteed-cleanup mechanism.

Never trust cleanup just because the program finished successfully.

If cleanup fails, emit an operational metric and alert/log it.

Never mount the Docker socket into a participant container.

---

## 12. Output and Checker Rules

Output checking must be deterministic and resource-bounded.

Supported checker behavior should be explicit, such as:

- exact normalized text;
- token comparison;
- numeric tolerance;
- approved custom checker.

Custom checkers are code too. Treat them as untrusted unless they are fully controlled by the operator.

When custom checkers are allowed, they must run under resource limits and isolation as well.

Never allow participant output to create unbounded memory consumption.

Enforce an output-size ceiling.

Do not store massive output in PostgreSQL.

---

## 13. Error and State-Transition Rules

Use domain-level errors.

Do not expose raw Docker, OS, PostgreSQL, or Redis exceptions directly to API clients.

Expected participant-facing categories include:

- `ACCEPTED`
- `WRONG_ANSWER`
- `COMPILE_ERROR`
- `RUNTIME_ERROR`
- `TIME_LIMIT`
- `MEMORY_LIMIT`
- `OUTPUT_LIMIT`
- `SYSTEM_ERROR`

Use guarded state transitions such as:

```text
QUEUED -> RUNNING
RUNNING -> FINISHED
RUNNING -> RETRYING
RETRYING -> RUNNING
RUNNING -> SYSTEM_ERROR
RETRYING -> SYSTEM_ERROR
```

A final result must not be overwritten by a stale worker.

Queue delivery is at-least-once unless proven otherwise. Assume duplicate delivery can happen.

Use:

- atomic state claims;
- attempt numbers;
- final-state guards;
- idempotent finalization;
- idempotent cleanup.

---

## 14. Reliability Rules

The system must degrade safely.

Expected behavior:

| Failure | Required behavior |
|---|---|
| Compile failure | `COMPILE_ERROR`, no retry |
| Wrong answer | `WRONG_ANSWER`, no retry |
| Timeout | Kill sandbox, `TIME_LIMIT` |
| Memory exceeded | Terminate sandbox, `MEMORY_LIMIT` |
| Runtime crash | `RUNTIME_ERROR` |
| Worker crash | Job becomes recoverable/retryable |
| Temporary DB failure | Bounded retry with backoff |
| Queue unavailable | Reject admission rather than accept unschedulable work |
| Host resource exhaustion | Stop/limit admission on affected capacity |
| Duplicate job | Idempotent state handling |

Never hide infrastructure failure as participant failure.

Never mark a job successful if result persistence failed.

---

## 15. Observability Rules

Every request and execution should have a correlation/trace ID.

Use structured logs.

At minimum track:

- request count;
- API latency p50/p95/p99;
- submission acceptance/rejection;
- queue depth;
- queue age;
- queue wait time;
- execution duration p50/p95/p99;
- compile duration;
- timeout rate;
- memory-limit rate;
- output-limit rate;
- worker utilization;
- sandbox cleanup failures;
- database latency;
- database connection-pool saturation;
- Redis errors;
- API error rate;
- retry count;
- throughput;
- estimated cost per 1,000 submissions.

Do not log secrets, full participant source code, credentials, or sensitive infrastructure information.

Logs should be useful for incident response without becoming an accidental data lake.

---

## 16. Performance Rules

Optimize the hot path before adding infrastructure.

Measure before claiming an optimization.

Priority order:

1. Remove unnecessary work.
2. Batch remote/database operations.
3. Avoid polling.
4. Bound concurrency.
5. Reuse warm worker nodes and cached runtime images.
6. Use efficient indexes and query plans.
7. Scale horizontally only when measurements justify it.

Never poll Docker/container state in short loops when a blocking completion primitive exists.

Never pull a language image for every submission.

Pre-pull/cache immutable runtime images on worker nodes.

Never perform one DB query per test case.

Never create one DB connection per query.

Never scale database connections without considering the total across all API and worker replicas.

Use `EXPLAIN (ANALYZE, BUFFERS)` for important production-like queries.

Use query-count tests for known hot paths.

---

## 17. Cost Rules

The goal is maximum practical scalability with minimum unnecessary spend.

Prefer:

- stateless API instances;
- autoscaled workers;
- short-lived execution containers;
- warm node/image caches;
- object storage for large/temporary artifacts;
- short retention periods;
- one-region deployment for the event unless multi-region is justified;
- managed infrastructure only when operational savings exceed the cost/complexity;
- small worker nodes followed by benchmark-driven scaling.

Avoid paying for:

- idle heavyweight clusters;
- redundant databases without measured need;
- unnecessary replicas;
- per-request image pulls;
- chatty internal API calls;
- N+1 database access;
- verbose permanent logs;
- premature Kafka/Kubernetes/service-mesh adoption.

Cost optimizations must not weaken sandbox isolation or correctness.

---

## 18. Caching Rules

Cache only data that is safe to cache.

Good cache candidates:

- immutable language definitions;
- immutable problem metadata;
- runtime image mappings;
- static configuration.

Do not create a complicated cache for submission state merely to avoid a cheap indexed PostgreSQL lookup.

Every cache needs:

- a clear invalidation model;
- a reason for existence;
- a measurable performance benefit.

No cache should become the source of truth for durable submission state.

---

## 19. Configuration and Secrets

Separate build-time and runtime configuration.

Runtime configuration may include:

- PostgreSQL URL;
- Redis URL;
- object storage configuration;
- execution concurrency;
- resource limits;
- logging/metrics configuration.

Never hard-code secrets.

Never commit secrets to Git.

Use environment injection or a secret manager in deployed environments.

Do not print secrets during debugging.

Use immutable runtime configuration within a process where practical; do not reload configuration from PostgreSQL on every submission.

---

## 20. Dependency Rules

Keep dependencies minimal.

Before adding a dependency, ask:

1. Does it materially reduce complexity or risk?
2. Is it maintained?
3. Does it create another network/service dependency?
4. Does it add measurable runtime or deployment cost?
5. Can the requirement be met safely with the existing stack?

Avoid adding libraries for trivial functionality.

Pin versions appropriately for reproducibility.

Audit dependencies for known security issues.

---

## 21. Testing Requirements

Every feature touching execution, queueing, database state, or security requires relevant tests.

### Unit tests

At minimum cover:

- validation;
- verdict mapping;
- limit validation;
- state transitions;
- output checking;
- command construction;
- retry classification.

### Integration tests

Cover:

- FastAPI + PostgreSQL;
- FastAPI + Redis;
- worker + Redis + PostgreSQL;
- worker + real Docker runtime where practical;
- finalization and retry behavior;
- cleanup behavior;
- duplicate delivery/idempotency.

### Security tests

Exercise at least:

- infinite loops;
- fork bombs/process explosions;
- memory exhaustion;
- CPU exhaustion;
- oversized output;
- filesystem traversal;
- symlink attacks;
- network access attempts;
- environment/secret access attempts;
- process inspection;
- attempts to inspect neighboring processes/files;
- attempts to access host mounts;
- attempts to access Docker socket;
- malformed source archives/input.

### Performance tests

Measure:

- submissions/sec;
- acknowledgement latency;
- queue wait p50/p95/p99;
- execution throughput;
- worker CPU/memory;
- PostgreSQL utilization;
- Redis utilization;
- cleanup rate;
- cost per 1,000 submissions.

Do not write performance tests that depend on unrealistic infinite resources.

---

## 22. Backend-Only Testing Without a Frontend

The backend must be fully testable without any UI.

Use these layers:

### API documentation

Use FastAPI's generated OpenAPI/Swagger interface for manual API exploration.

Typical local endpoint:

```text
http://localhost:<port>/docs
```

### cURL smoke tests

Example submission:

```bash
curl -X POST http://localhost:8000/v1/submissions \
  -H 'Content-Type: application/json' \
  -d '{
    "problem_id": 1,
    "language_id": 1,
    "source_code": "print(input())"
  }'
```

Then retrieve the returned ID:

```bash
curl http://localhost:8000/v1/submissions/<submission_id>
```

### Useful backend-only verification flow

```text
curl POST submission
        |
        v
   FastAPI API
        |
        +----> PostgreSQL row = QUEUED
        |
        +----> Redis job
                  |
                  v
               Worker
                  |
                  v
             Docker sandbox
                  |
                  v
             Judge/checker
                  |
                  v
             PostgreSQL result
                  |
                  v
curl GET submission
```

### Test cases to manually demonstrate

At minimum demonstrate:

1. Accepted program.
2. Wrong answer.
3. Compile error.
4. Runtime error.
5. Infinite loop / time limit.
6. Memory exhaustion.
7. Oversized output.
8. Network access denied.
9. Host filesystem access denied.
10. Multiple concurrent submissions.
11. Worker restart/recovery.
12. Duplicate queue delivery/idempotency.

### Useful tools

The agent may use:

- `curl` / HTTP clients;
- FastAPI `/docs`;
- `pytest`;
- Docker CLI for inspection only when appropriate;
- `docker logs` for controlled local debugging;
- PostgreSQL CLI/read-only diagnostics;
- Redis CLI/read-only diagnostics;
- load-testing tools such as Locust, k6, or an equivalent approved tool.

Do not use a UI as evidence that the backend works. The API, worker, database, queue, and sandbox must each be independently verifiable.

---

## 23. Test Data Rules

Provide deterministic seed data for local development.

Seeds should be:

- small;
- reproducible;
- safe to run repeatedly;
- free of credentials;
- explicit about runtime image versions.

Do not use production data for local tests.

Do not copy real participant submissions into fixtures unless explicitly authorized and sanitized.

---

## 24. Migrations

Use Alembic or the project's approved migration system.

Every schema change requires:

- migration script;
- forward migration test;
- downgrade strategy when practical;
- index/constraint review;
- BCNF review;
- query-plan review for affected hot paths.

Never manually modify production tables as a hidden deployment step.

Never change a migration that has already been applied to shared/production environments; create a new migration instead.

---

## 25. API Compatibility

Do not silently break API contracts.

When changing an endpoint:

- update Pydantic schemas;
- update tests;
- update OpenAPI behavior;
- update documentation;
- consider backward compatibility.

Do not expose internal implementation details such as Docker exception strings to clients.

---

## 26. Code Quality Rules

Follow the existing backend layering:

```text
API routes
    -> services
        -> repositories
            -> PostgreSQL

services
    -> queue
    -> judge
        -> sandbox abstraction
            -> Docker executor
```

Routes handle HTTP concerns only.

Services handle business logic.

Repositories handle database access.

Sandbox interfaces hide runtime-specific details.

Workers orchestrate jobs and call services; services must not secretly spawn unmanaged background threads.

Prefer dependency injection and explicit interfaces.

Use typed Python models and clear domain types.

Keep functions focused.

Avoid giant “god” services.

Write comments explaining non-obvious security/performance decisions, not obvious syntax.

---

## 27. Async Rules

Use async I/O where the stack supports it.

Do not put blocking operations directly into the async event loop.

For blocking SDK calls, use an appropriate executor/thread boundary or an async-capable implementation.

Never block the API event loop with:

- compilation;
- participant execution;
- long filesystem operations;
- blocking Docker operations;
- long database operations.

The API should remain responsive while workers execute submissions.

---

## 28. Resource Cleanup Invariants

Every resource acquisition must have a cleanup path.

Resources include:

- containers;
- temporary directories;
- file descriptors;
- DB sessions;
- Redis consumers/connections;
- subprocesses;
- object-storage uploads;
- locks.

Use context managers, `try/finally`, or equivalent deterministic cleanup mechanisms.

A failed execution must not leak a running container.

A worker crash must not leave abandoned jobs permanently invisible.

---

## 29. Change Management

Before implementing a non-trivial change:

1. Identify affected components.
2. Check the PRD and architecture docs.
3. Check database implications.
4. Check security implications.
5. Check performance implications.
6. Implement the smallest correct change.
7. Add/update tests.
8. Run targeted checks.
9. Run the broader suite.
10. Review the final diff.

Do not refactor unrelated code merely because it is tempting.

Do not mix formatting-only changes with functional changes unless necessary.

---

## 30. “Do Not Guess” Rule

Never guess when the repository can answer the question.

Before changing behavior, inspect:

- current code;
- tests;
- configuration;
- migrations;
- existing documentation;
- dependency versions;
- runtime behavior.

If an assumption materially affects security, correctness, cost, or production behavior, state the assumption and verify it before proceeding.

---

## 31. Performance Anti-Patterns — Explicitly Forbidden

Do not introduce any of the following without an approved, measured justification:

```text
N+1 database queries
N+1 object-storage calls
N+1 Docker API calls
N+1 status polls
N+1 image pulls
N+1 Redis round trips
unbounded asyncio.gather()
unbounded queue growth
one DB connection per query
one transaction per test case
one container per test case when one sandbox can safely execute the suite
polling every 50–100ms for completion
SELECT * on hot endpoints
large OFFSET pagination at scale
full source code in Redis payloads
large logs in PostgreSQL hot tables
synchronous code execution inside HTTP requests
retrying deterministic participant failures
```

A measured optimization may justify a deviation, but the reason and measurements must be documented.

---

## 32. Security Anti-Patterns — Explicitly Forbidden

Never introduce:

```text
privileged containers
root participant containers
host filesystem mounts
Docker socket mounts
host network mode
unrestricted participant network access
hard-coded credentials
secrets in Git
shell interpolation of participant input
unsanitized paths
arbitrary runtime image names from clients
unbounded process creation
missing execution timeouts
missing memory limits
missing PID limits
missing output limits
silent sandbox cleanup failures
logging of credentials/secrets
trusting a queue to provide exactly-once processing
```

---

## 33. Definition of Done

A backend change is not complete merely because it “works on localhost”.

For a meaningful feature, the agent should be able to show:

- implementation;
- automated tests;
- relevant security coverage;
- relevant performance/query checks;
- migration changes if needed;
- documentation updates if behavior changed;
- reproducible local startup;
- backend-only verification steps;
- no leaked resources;
- no secrets in the diff;
- clean or intentionally explained working tree.

For execution-related work, verify at least one success path and the relevant failure/attack paths.

---

## 34. Final Pre-Commit Checklist

Before requesting permission to commit, verify:

- [ ] No secrets or credentials are present.
- [ ] No accidental frontend work was added.
- [ ] No direct push was performed.
- [ ] No commit was created without permission.
- [ ] Tests pass.
- [ ] Security tests relevant to the change pass.
- [ ] Database migrations are correct.
- [ ] BCNF constraints remain satisfied.
- [ ] No obvious N+1 behavior was introduced.
- [ ] Query counts remain bounded.
- [ ] Blocking work is not on the API event loop.
- [ ] Worker concurrency remains bounded.
- [ ] Sandbox cleanup is guaranteed.
- [ ] Docker limits are applied before participant execution.
- [ ] Runtime images remain immutable/pinned.
- [ ] Logs do not expose secrets or unnecessary participant data.
- [ ] Documentation reflects intentional behavior changes.
- [ ] `git diff` has been reviewed completely.

After this checklist passes, stop and ask for permission before committing/pushing.

---

## 35. Git Permission Gate — Final Rule

**The default Git state is read-only.**

The agent may inspect Git freely, but may not mutate remote Git state and may not create commits unless the human explicitly authorizes those operations.

When the human says to proceed with Git/PR operations, the agent must still:

```text
new branch only
      ↓
review diff
      ↓
run tests/checks
      ↓
commit
      ↓
push branch
      ↓
open PR
      ↓
stop and wait for review
```

Never bypass the permission gate.
Never push directly to the default/protected branch.
Never force-push unless explicitly authorized for that exact branch and operation.
Never merge unless explicitly authorized.

**No explicit permission = no commit, no push, no PR.**

---

## 19. Scalability and Database Guardrails

These are implementation-level rules, not optional suggestions.

### Database access

- No N+1 queries.
- No ORM lazy-loading inside loops on hot paths.
- No `SELECT *` for API/worker hot queries.
- No database connection per query.
- No transaction kept open while a sandbox executes.
- Use bulk reads/writes for test cases and per-test results.
- Use indexes based on real query patterns and verify with `EXPLAIN (ANALYZE, BUFFERS)`.
- Review new indexes for write amplification and redundancy.

### Pagination

All growing list endpoints must use bounded cursor/keyset pagination.

Use a deterministic unique ordering, normally:

```sql
ORDER BY created_at DESC, id DESC
```

with a matching cursor predicate:

```sql
WHERE (created_at, id) < (:created_at, :id)
```

Never add arbitrary unbounded `OFFSET` pagination to a large table.

### Query budget

Preferred normal execution budget:

```text
Status GET:        1 indexed SELECT
Admission:         1 DB transaction + 1 queue enqueue
Worker metadata:   1 claim + 1 metadata read + 1 test batch read
Finalization:      1 DB transaction
```

The number is a target for efficient design, not a license to make correctness fragile. Any significant increase requires investigation.

### Connection pooling

Use bounded connection pools for PostgreSQL, Redis and HTTP clients. Total database connections across all replicas must stay below safe capacity.

Never respond to latency problems by blindly increasing connection counts.

### Concurrency

Every worker must use a strict local concurrency limit.

The queue distributes work across nodes; the semaphore protects an individual node.

Never create unbounded execution tasks with `asyncio.gather()`.

### Backpressure

- Bound queue length or admission capacity according to deployment capabilities.
- Reject/shed new work when safe capacity is exhausted.
- Prefer a clear `429`/`503` over silently accumulating work that cannot finish in an acceptable time.
- Autoscaling should use queue depth/age plus resource utilization, not request count alone.

### Caching

Only cache immutable/safely cacheable metadata. Do not cache authoritative submission results in a way that can return stale correctness data.

### Large data

Do not store large stdout/stderr blobs, binaries, container logs or oversized source archives in PostgreSQL. Store object keys and compact metrics in the database and use object-storage lifecycle rules.

### Cost discipline

Before adding infrastructure, answer:

1. What measured bottleneck does it solve?
2. What additional failure mode does it introduce?
3. What is its baseline and per-request cost?
4. Can the current architecture solve the problem by tuning/indexing/batching instead?

Do not add Kubernetes, Kafka, service meshes, extra databases or permanent overprovisioning without evidence.

---

## 20. Code Quality Guardrails

- Keep functions small enough to review and test.
- Prefer explicit data flow over hidden global state.
- Keep domain logic independent from FastAPI, Redis and Docker SDK details.
- Use dependency injection for repositories and infrastructure adapters.
- Use typed interfaces/protocols at infrastructure boundaries.
- Name variables and functions by intent, not implementation trivia.
- Avoid premature abstractions; abstract at genuine replacement/testing boundaries.
- Do not duplicate business rules across API routes and workers.
- Add tests for every state transition and failure mode.
- Keep configuration centralized and typed.
- Do not silently swallow exceptions.
- Do not catch broad exceptions unless converting them at a deliberate boundary and preserving context.
- Never log secrets or unrestricted participant output.
- Add comments for security/performance reasons, not to narrate obvious code.
- Keep migrations forward-only and reproducible.
- Do not manually edit production schema outside migrations.

### Required checks before completion

```text
format
lint
typecheck
unit tests
integration tests
security tests
query-count tests
smoke test
```

For performance-sensitive changes also run the relevant load/benchmark scenario and record the result.

---

## 21. Testing the Backend Without a Frontend

The backend must be fully testable without any UI.

### API smoke test

Use `curl` or HTTPie to submit source code directly:

```bash
curl -X POST http://localhost:8000/v1/submissions \
  -H 'Content-Type: application/json' \
  -d '{
    "problem_id": 1,
    "language_id": 1,
    "source_code": "print(input())"
  }'
```

Capture the returned `submission_id`, then query:

```bash
curl http://localhost:8000/v1/submissions/<submission_id>
```

The backend must expose enough state to verify queueing, execution, finalization and cleanup through API responses/logs/metrics without a browser.

### Automated test layers

1. Unit tests — pure business logic, state transitions, checkers and limit calculations.
2. Integration tests — FastAPI + PostgreSQL + Redis.
3. Sandbox tests — worker + Docker runtime.
4. Security tests — hostile programs and escape attempts.
5. Load tests — concurrent HTTP submissions and worker pressure.
6. Failure-injection tests — worker crash, Redis interruption, DB retry and container termination.

### Debugging rule

When a backend test fails, inspect the actual state transition and dependency behavior. Do not "fix" flaky tests by increasing arbitrary sleeps. Prefer deterministic waits, queue acknowledgements, polling with bounded backoff only where an external API forces it, or direct event/state checks.

---

## 22. Documentation Synchronization

When changing a cross-cutting practice, update the appropriate project markdown file in the same change:

```text
Requirement       -> prd.md
Architecture      -> architecture.md
Code structure    -> backend_structure.md
Schema/query      -> database_structure.md
Implementation    -> implementation_plan.md
Agent behavior    -> rules.md
```

Do not let code silently drift away from the documented security, scalability or database model.

---

## 23. Git Permission Gate — Final Reminder

The repository must remain local until the human explicitly authorizes Git operations.

Without explicit permission:

```text
NO COMMIT
NO PUSH
NO PR
NO MERGE
```

After explicit permission:

```text
new task branch
    -> review diff
    -> run checks
    -> commit
    -> push branch
    -> create PR
    -> STOP and wait for human review
```

Never push directly to the protected/default branch. Never force-push shared history unless separately and explicitly authorized.
