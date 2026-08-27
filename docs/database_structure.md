# Database Structure — Remote Runtime Environment (BCNF)

## 1. Design Goals

The relational design is normalized to **Boyce-Codd Normal Form (BCNF)** while keeping hot-path queries simple. BCNF is stronger than 3NF: for every non-trivial functional dependency X → Y, X must be a superkey of its relation.

The database stores durable metadata and compact execution results. Large source archives and verbose logs should be stored in object storage when they exceed the relational size budget.

## 2. Entity Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ SUBMISSIONS : creates
    CONTESTS ||--o{ PROBLEMS : contains
    PROBLEMS ||--o{ TEST_CASES : has
    LANGUAGES ||--o{ LANGUAGE_VERSIONS : has
    LANGUAGE_VERSIONS ||--o{ SUBMISSIONS : uses
    PROBLEMS ||--o{ SUBMISSIONS : receives
    SUBMISSIONS ||--o{ TEST_CASE_RESULTS : produces
    TEST_CASES ||--o{ TEST_CASE_RESULTS : evaluated_by
    SUBMISSIONS ||--o| EXECUTION_SUMMARIES : has

    USERS {
        uuid id PK
        varchar external_ref UK
        varchar display_name
        timestamptz created_at
    }

    CONTESTS {
        bigint id PK
        varchar name
        timestamptz starts_at
        timestamptz ends_at
        varchar status
    }

    PROBLEMS {
        bigint id PK
        bigint contest_id FK
        varchar code
        varchar title
        int time_limit_ms
        int memory_limit_mb
        int output_limit_bytes
        timestamptz created_at
    }

    TEST_CASES {
        bigint id PK
        bigint problem_id FK
        int case_no
        varchar input_object_key
        varchar expected_object_key
        boolean is_hidden
        bigint version
    }

    LANGUAGES {
        smallint id PK
        varchar code UK
        varchar name
    }

    LANGUAGE_VERSIONS {
        bigint id PK
        smallint language_id FK
        varchar version
        varchar runtime_image
        varchar image_digest
        boolean active
    }

    SUBMISSIONS {
        uuid id PK
        uuid user_id FK
        bigint problem_id FK
        bigint language_version_id FK
        varchar status
        varchar verdict
        varchar source_object_key
        int attempt_count
        timestamptz created_at
        timestamptz started_at
        timestamptz finished_at
    }

    TEST_CASE_RESULTS {
        uuid submission_id PK,FK
        bigint test_case_id PK,FK
        varchar verdict
        int execution_time_ms
        int memory_kb
        bigint stdout_bytes
        bigint stderr_bytes
    }

    EXECUTION_SUMMARIES {
        uuid submission_id PK,FK
        int execution_time_ms
        int memory_kb
        int tests_total
        int tests_passed
        varchar artifact_object_key
    }
```

## 3. Why This Is BCNF

### Functional-dependency rule

The schema is designed so that every non-trivial functional dependency has a determinant that is a candidate key (and therefore a superkey). This satisfies BCNF for every base relation.

### Candidate keys and determinants

| Relation | Candidate keys / determinants | Why BCNF holds |
|---|---|---|
| `users` | `id`, `external_ref` | Both are unique determinants of the row. |
| `contests` | `id` | `id` is the only declared determinant of contest attributes. |
| `languages` | `id`, `code` | Both uniquely identify a language. |
| `language_versions` | `id`, (`language_id`, `version`), `image_digest` | Each declared determinant is unique. |
| `problems` | `id`, (`contest_id`, `code`) | Both identify exactly one problem. |
| `test_cases` | `id`, (`problem_id`, `version`, `case_no`) | Both identify exactly one test case. |
| `submissions` | `id` | Submission attributes depend on the submission identifier. |
| `test_case_results` | (`submission_id`, `test_case_id`) | Every result attribute describes one submission/test-case pair. |
| `execution_summaries` | `submission_id` | One summary exists per submission. |

### Important design point

Foreign-key dependencies do not violate BCNF. For example, `problem_id → contest_id` is a dependency across entities, but `contest_id` is not duplicated inside `submissions`, and `problem_id` is itself the key of the `problems` relation. Likewise, `language_version_id → language_id` lives in `language_versions`, where `language_version_id` is the primary key.

The schema therefore avoids the classic BCNF violation where a non-key determinant is stored alongside attributes that belong to another entity.

### 1NF / 2NF / 3NF relationship

BCNF implies 3NF, 2NF and 1NF under the usual relational assumptions. The earlier 3NF design therefore did not need a semantic split merely to claim BCNF; instead, this version makes the candidate keys and functional dependencies explicit and enforces all business uniqueness conditions with keys/unique constraints.

### BCNF verification rule for implementation

When adding a new table, document:

1. the candidate keys;
2. every business functional dependency that is intentionally enforced;
3. the unique constraint or primary key that makes each determinant a superkey.

If a new dependency has a determinant that is not a candidate key, split the relation before merging it into the production schema.

## 4. PostgreSQL DDL

```sql
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    external_ref VARCHAR(128) NOT NULL UNIQUE,
    display_name VARCHAR(120) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE contests (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NOT NULL,
    status VARCHAR(20) NOT NULL,
    CHECK (ends_at > starts_at),
    CHECK (status IN ('DRAFT', 'SCHEDULED', 'LIVE', 'ENDED', 'ARCHIVED'))
);

CREATE TABLE languages (
    id SMALLSERIAL PRIMARY KEY,
    code VARCHAR(32) NOT NULL UNIQUE,
    name VARCHAR(80) NOT NULL
);

CREATE TABLE language_versions (
    id BIGSERIAL PRIMARY KEY,
    language_id SMALLINT NOT NULL REFERENCES languages(id),
    version VARCHAR(64) NOT NULL,
    runtime_image VARCHAR(255) NOT NULL,
    image_digest CHAR(71) NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (language_id, version),
    UNIQUE (image_digest)
);

CREATE TABLE problems (
    id BIGSERIAL PRIMARY KEY,
    contest_id BIGINT NOT NULL REFERENCES contests(id),
    code VARCHAR(32) NOT NULL,
    title VARCHAR(200) NOT NULL,
    time_limit_ms INTEGER NOT NULL,
    memory_limit_mb INTEGER NOT NULL,
    output_limit_bytes INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (contest_id, code),
    CHECK (time_limit_ms > 0),
    CHECK (memory_limit_mb > 0),
    CHECK (output_limit_bytes > 0)
);

CREATE TABLE test_cases (
    id BIGSERIAL PRIMARY KEY,
    problem_id BIGINT NOT NULL REFERENCES problems(id) ON DELETE CASCADE,
    case_no INTEGER NOT NULL,
    input_object_key VARCHAR(512) NOT NULL,
    expected_object_key VARCHAR(512) NOT NULL,
    is_hidden BOOLEAN NOT NULL DEFAULT TRUE,
    version BIGINT NOT NULL DEFAULT 1,
    UNIQUE (problem_id, version, case_no)
);

CREATE TABLE submissions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    problem_id BIGINT NOT NULL REFERENCES problems(id),
    language_version_id BIGINT NOT NULL REFERENCES language_versions(id),
    status VARCHAR(20) NOT NULL,
    verdict VARCHAR(24),
    source_object_key VARCHAR(512) NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    CHECK (status IN ('QUEUED', 'RUNNING', 'RETRYING', 'FINISHED', 'SYSTEM_ERROR')),
    CHECK (verdict IS NULL OR verdict IN (
        'ACCEPTED',
        'WRONG_ANSWER',
        'COMPILE_ERROR',
        'RUNTIME_ERROR',
        'TIME_LIMIT',
        'MEMORY_LIMIT',
        'OUTPUT_LIMIT',
        'SYSTEM_ERROR'
    )),
    CHECK (attempt_count >= 0)
);

CREATE TABLE test_case_results (
    submission_id UUID NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
    test_case_id BIGINT NOT NULL REFERENCES test_cases(id),
    verdict VARCHAR(24) NOT NULL,
    execution_time_ms INTEGER,
    memory_kb INTEGER,
    stdout_bytes BIGINT NOT NULL DEFAULT 0,
    stderr_bytes BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (submission_id, test_case_id),
    CHECK (stdout_bytes >= 0),
    CHECK (stderr_bytes >= 0)
);

CREATE TABLE execution_summaries (
    submission_id UUID PRIMARY KEY REFERENCES submissions(id) ON DELETE CASCADE,
    execution_time_ms INTEGER,
    memory_kb INTEGER,
    tests_total INTEGER NOT NULL,
    tests_passed INTEGER NOT NULL,
    artifact_object_key VARCHAR(512),
    CHECK (tests_total >= 0),
    CHECK (tests_passed >= 0),
    CHECK (tests_passed <= tests_total)
);
```

## 5. Index Strategy

Create indexes for actual access patterns, not every column.

```sql
-- Status endpoint is a primary-key lookup; no extra index is needed.

-- Operator dashboard / participant history.
CREATE INDEX idx_submissions_user_created
    ON submissions (user_id, created_at DESC);

-- Contest/problem leaderboard or problem submissions.
CREATE INDEX idx_submissions_problem_created
    ON submissions (problem_id, created_at DESC);

-- Worker/admin scans of queued work if the DB is ever used for reconciliation.
CREATE INDEX idx_submissions_status_created
    ON submissions (status, created_at)
    WHERE status IN ('QUEUED', 'RETRYING');

CREATE INDEX idx_test_cases_problem_version_case
    ON test_cases (problem_id, version, case_no);

CREATE INDEX idx_test_case_results_test_case
    ON test_case_results (test_case_id);
```

The status endpoint should use the primary key on `submissions.id`, giving an indexed O(log n) lookup in the relational engine.

## 6. Query Patterns

### Create submission

```sql
INSERT INTO submissions (
    user_id,
    problem_id,
    language_version_id,
    status,
    source_object_key
)
VALUES (
    :user_id,
    :problem_id,
    :language_version_id,
    'QUEUED',
    :source_object_key
)
RETURNING id, status, created_at;
```

### Claim a job

```sql
UPDATE submissions
SET status = 'RUNNING',
    started_at = COALESCE(started_at, NOW()),
    attempt_count = attempt_count + 1
WHERE id = :submission_id
  AND status IN ('QUEUED', 'RETRYING')
RETURNING id;
```

Only the worker that receives a row is allowed to continue.

### Load execution context

```sql
SELECT
    s.id,
    s.source_object_key,
    p.id AS problem_id,
    p.time_limit_ms,
    p.memory_limit_mb,
    p.output_limit_bytes,
    lv.version AS language_version,
    lv.runtime_image,
    lv.image_digest
FROM submissions AS s
JOIN problems AS p
  ON p.id = s.problem_id
JOIN language_versions AS lv
  ON lv.id = s.language_version_id
WHERE s.id = :submission_id;
```

Then load all test cases for the selected problem/version in one query:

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

Do not execute a SQL statement once per test case.

## 7. Finalization

For many per-test results, use a single transaction and bulk insert.

```sql
BEGIN;

INSERT INTO test_case_results (
    submission_id,
    test_case_id,
    verdict,
    execution_time_ms,
    memory_kb,
    stdout_bytes,
    stderr_bytes
)
VALUES
    -- bulk parameter set
    (...), (...), (...)
ON CONFLICT (submission_id, test_case_id)
DO UPDATE SET
    verdict = EXCLUDED.verdict,
    execution_time_ms = EXCLUDED.execution_time_ms,
    memory_kb = EXCLUDED.memory_kb,
    stdout_bytes = EXCLUDED.stdout_bytes,
    stderr_bytes = EXCLUDED.stderr_bytes;

INSERT INTO execution_summaries (
    submission_id,
    execution_time_ms,
    memory_kb,
    tests_total,
    tests_passed,
    artifact_object_key
)
VALUES (
    :submission_id,
    :execution_time_ms,
    :memory_kb,
    :tests_total,
    :tests_passed,
    :artifact_object_key
)
ON CONFLICT (submission_id)
DO UPDATE SET
    execution_time_ms = EXCLUDED.execution_time_ms,
    memory_kb = EXCLUDED.memory_kb,
    tests_total = EXCLUDED.tests_total,
    tests_passed = EXCLUDED.tests_passed,
    artifact_object_key = EXCLUDED.artifact_object_key;

UPDATE submissions
SET status = 'FINISHED',
    verdict = :verdict,
    finished_at = NOW()
WHERE id = :submission_id
  AND status IN ('RUNNING', 'RETRYING');

COMMIT;
```

## 8. Why `execution_summaries` Is Separate

The summary is separated from `submissions` because execution metrics are a different fact produced by the runtime. This keeps submission identity/state independent from execution-specific metrics and allows the summary to grow without bloating the hot submission row.

It also makes the common status API cheap: return submission state plus one one-to-one summary record when finalized.

## 9. What Should NOT Be Stored in PostgreSQL

Avoid placing large or transient content directly into hot relational tables:

- complete stdout for every test case;
- complete stderr for every test case;
- compiled binaries;
- huge source archives;
- container logs;
- core dumps.

Instead, store an object key such as:

```text
submissions/2026/08/27/01JXYZ/source.txt
submissions/2026/08/27/01JXYZ/logs.json.gz
```

and apply short lifecycle retention to those objects.

## 10. Referential Integrity

Foreign keys guarantee that:

- every problem belongs to an existing contest;
- every test case belongs to an existing problem;
- every language version belongs to an existing language;
- every submission references an existing user, problem and language version;
- every result references an existing submission and test case.

Use `ON DELETE CASCADE` only for child data that has no meaning without its parent. Do not cascade-delete business-critical contest history accidentally.

## 11. State Constraints

The application owns the state machine, while database constraints prevent impossible values.

Recommended transitions:

```text
QUEUED -> RUNNING
RUNNING -> FINISHED
RUNNING -> RETRYING
RETRYING -> RUNNING
RUNNING -> SYSTEM_ERROR
RETRYING -> SYSTEM_ERROR
```

Final verdicts are immutable from the perspective of normal participant requests.

## 12. N+1 Prevention Checklist

### Bad

```text
SELECT submissions ...
for submission in submissions:
    SELECT problem ...
    SELECT language ...
```

### Good

```sql
SELECT
    s.id,
    p.code AS problem_code,
    lv.version AS language_version,
    s.status,
    s.verdict
FROM submissions AS s
JOIN problems AS p ON p.id = s.problem_id
JOIN language_versions AS lv ON lv.id = s.language_version_id
WHERE s.user_id = :user_id
ORDER BY s.created_at DESC
LIMIT :limit;
```

For detail pages, fetch related data in one query or a bounded set of queries. ORM eager-loading should be explicit when lists are rendered.

## 13. Pagination

Avoid offset pagination for very large submission histories.

Prefer keyset pagination:

```sql
SELECT id, status, verdict, created_at
FROM submissions
WHERE user_id = :user_id
  AND (created_at, id) < (:cursor_created_at, :cursor_id)
ORDER BY created_at DESC, id DESC
LIMIT 50;
```

Create a matching index:

```sql
CREATE INDEX idx_submissions_user_created_id
    ON submissions (user_id, created_at DESC, id DESC);
```

This remains efficient as a participant's history grows.

## 14. Transaction Isolation

Use PostgreSQL's default `READ COMMITTED` for most API operations. Keep transactions short.

Use row-level conditional updates for job claims instead of holding locks while code executes.

Never keep a database transaction open while a participant program is running.

## 15. Connection Budget

A rough production calculation:

```text
Total DB connections
≈ API replicas × API pool max
 + worker replicas × worker pool max
 + admin/migration connections
```

Keep this below the database's safe connection capacity. More connections are not automatically faster.

## 16. Data Retention

Suggested policy for a club event:

| Data | Retention | Storage |
|---|---:|---|
| Submission metadata | 30–90 days | PostgreSQL |
| Execution summary | 30–90 days | PostgreSQL |
| Per-test compact results | 30–90 days | PostgreSQL |
| Source artifacts | 7–30 days | Object storage |
| Verbose logs | 1–7 days | Object storage |
| Temporary sandbox files | Minutes | Worker local disk |

Retention should be configurable.

## 17. Optional Multi-Tenant/Contest Isolation

For a single GDG event, `contest_id` on `problems` is sufficient. If the platform later serves many organizations, add a `organizations` table and make contest ownership explicit rather than duplicating organization names across rows.

Do not introduce tenant columns everywhere until there is a real multi-tenant requirement.

## 18. Recommended Migration Strategy

Use Alembic migrations:

```text
001_initial_schema
002_indexes
003_submission_state_constraints
004_execution_summary
005_retention_metadata
```

Never alter production tables manually as part of application deployment.

## 19. Performance Verification

For the recruitment demo, include EXPLAIN plans for the hot queries:

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, status, verdict
FROM submissions
WHERE id = :submission_id;
```

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, case_no, input_object_key, expected_object_key
FROM test_cases
WHERE problem_id = :problem_id
  AND version = :version
ORDER BY case_no;
```

The submission status lookup should use the primary-key index. The test-case query should use an index beginning with `(problem_id, version, case_no)`.

## 20. Final Schema Decision — BCNF

The recommended durable core is:

```text
users
contests
problems
languages
language_versions
test_cases
submissions
test_case_results
execution_summaries
```

This is normalized to BCNF, supports the required foreign-key integrity, and keeps the high-frequency status path small. BCNF is achieved without denormalizing the hot path or duplicating descriptive attributes. Queue state, worker state and large execution artifacts remain outside the relational model where they can be handled more efficiently.

---

# 21. Scalability, Indexing, Pagination and Query Standards

## 21.1 Indexing policy

Indexes are part of the schema contract and must be driven by real access patterns.

### Required hot-path indexes

```sql
-- Participant history / keyset pagination
CREATE INDEX idx_submissions_user_created_id
    ON submissions (user_id, created_at DESC, id DESC);

-- Problem history / operator queries when required
CREATE INDEX idx_submissions_problem_created_id
    ON submissions (problem_id, created_at DESC, id DESC);

-- Reconciliation of actionable jobs
CREATE INDEX idx_submissions_status_created
    ON submissions (status, created_at, id)
    WHERE status IN ('QUEUED', 'RETRYING');

-- Test-case batch retrieval
CREATE INDEX idx_test_cases_problem_version_case
    ON test_cases (problem_id, version, case_no);
```

The submission primary key remains the index for `GET /submissions/{id}`.

Do not create indexes on low-selectivity columns simply because they exist. Indexes increase storage, write amplification, vacuum work and maintenance cost.

## 21.2 Composite-index rules

For a query like:

```sql
WHERE user_id = :user_id
  AND (created_at, id) < (:created_at, :id)
ORDER BY created_at DESC, id DESC
LIMIT :limit
```

the index must begin with `(user_id, created_at, id)`.

The index definition, query predicate and ordering must be designed together.

## 21.3 Pagination standard

All potentially large list APIs must use keyset pagination.

Canonical query:

```sql
SELECT id, status, verdict, created_at
FROM submissions
WHERE user_id = :user_id
  AND (created_at, id) < (:cursor_created_at, :cursor_id)
ORDER BY created_at DESC, id DESC
LIMIT :limit;
```

Rules:

- use a stable unique tie-breaker;
- enforce a maximum page size;
- encode cursors opaquely;
- reject malformed or cross-user cursors;
- do not expose unbounded `OFFSET` pagination for large collections;
- document the ordering semantics of each endpoint.

## 21.4 Query-count budgets

Typical hot-path targets:

```text
GET submission:
  1 indexed SELECT

Worker execution context:
  1 atomic claim
  1 metadata SELECT with joins
  1 test-case batch SELECT
  1 finalization transaction
```

The exact count may change when features require it, but every extra round trip must be justified.

## 21.5 N+1 prevention

Never retrieve related rows in an application loop.

Bad:

```python
for submission in submissions:
    problem = await problem_repository.get(submission.problem_id)
    language = await language_repository.get(submission.language_version_id)
```

Good:

```sql
SELECT
    s.id,
    p.code,
    lv.version,
    s.status,
    s.verdict
FROM submissions s
JOIN problems p ON p.id = s.problem_id
JOIN language_versions lv ON lv.id = s.language_version_id
WHERE s.user_id = :user_id
ORDER BY s.created_at DESC, s.id DESC
LIMIT :limit;
```

## 21.6 Query-plan verification

For all hot queries, store an expected access pattern and verify periodically with:

```sql
EXPLAIN (ANALYZE, BUFFERS) ...;
```

Watch for:

- sequential scans on large hot tables;
- unexpected sort operations;
- excessive row estimates;
- repeated nested-loop behavior on large datasets;
- index scans that still fetch excessive rows;
- connection/pool contention.

Do not force an index blindly. Fix the query/data distribution or index design based on evidence.

## 21.7 Write amplification and retention

Keep PostgreSQL rows compact. Large stdout/stderr, binaries, logs and source archives belong in object storage with lifecycle expiration.

Use retention policies to prevent historical event data from becoming an unbounded database growth problem.

## 21.8 Partitioning policy

Do not partition tables preemptively.

Consider time-based partitioning only when measurements show that submission/result volume, retention deletes or index maintenance justify it. The initial event workload should prefer ordinary indexed tables for lower operational complexity.

## 21.9 Connection budgeting

The safe connection budget is approximately:

```text
API replicas × API pool max
+ worker replicas × worker pool max
+ migrations/admin
+ observability/maintenance
< database connection capacity
```

Connection pools must be bounded and coordinated across services.

## 21.10 BCNF maintenance rule

The schema must remain in BCNF unless a deliberate, documented exception is approved.

Before adding a table/column relationship:

1. identify candidate keys;
2. write the important functional dependencies;
3. verify every non-trivial determinant is a superkey;
4. identify partial/transitive dependencies;
5. decompose relations when required;
6. add constraints for candidate keys and foreign keys;
7. review index implications after normalization.

Normalization must not be used as an excuse for accidental N+1 access. Query joins and projection queries should preserve performance while keeping the stored facts normalized.
