# Remote Runtime Environment (RRE)

A secure, deterministic, highly scalable, and cost-efficient remote code execution engine built for competitive programming, automated grading, and high-throughput execution events.

---

## Key Architecture Principles

1. **Host Isolation**: Untrusted participant code never executes within the API or host control plane; all execution occurs inside disposable, unprivileged Docker sandboxes with `network=none`, dropped capabilities, read-only root filesystems, and strict CPU/memory/PID limits.
2. **Deterministic Evaluation**: Immutable language runtime digests, fixed random seeds, and isolated output checking guarantee identical verdicts for identical submissions.
3. **Multi-Core & Concurrency-Aware**: API runs async workers, and execution workers run a multi-process pool with optional CPU-core pinning (`cpuset_cpus`) to eliminate noisy neighbor contention.
4. **Resilient Scheduling**: Redis Streams with consumer groups for durable transient job dispatching; PostgreSQL (BCNF normalized) as the source of truth for submission state and relational metadata.
5. **No N+1 Resource Leaks**: Bounded queries, object storage for large output logs/source files, and guaranteed `try...finally` container cleanup.

---

## Repository Layout

```text
├── app/
│   ├── main.py                  # FastAPI Application Entrypoint
│   ├── api/                     # REST API routes, dependencies, and error handlers
│   ├── core/                    # App settings, logging, security, Prometheus metrics
│   ├── db/                      # SQLAlchemy session, BCNF models, repositories
│   ├── schemas/                 # Pydantic v2 schemas for API validation & verdicts
│   ├── services/                # Submission, Judge, Test, and Result business logic
│   ├── queue/                   # Redis Streams queue producer and consumer
│   ├── storage/                 # Object storage abstraction (S3 / Local filesystem)
│   ├── sandbox/                 # Sandbox executor abstraction, Docker runner, limits, output checker
│   └── workers/                 # Background execution runner and multi-core worker pool
├── docs/                        # PRD, Architecture, Database, Backend structure, Implementation plan
├── infra/
│   ├── compose/                 # Docker Compose (PostgreSQL, Redis, MinIO)
│   └── docker/                  # API & Worker container Dockerfiles
├── migrations/                  # Alembic database migrations
├── runtime-images/              # Language sandbox Dockerfiles (Python, C++, etc.)
├── scripts/                     # Seeding, queue inspection, image pre-pulling scripts
├── tests/                       # Unit, API, security, and integration tests
├── .env.example                 # Environment variables template
├── pyproject.toml               # Python project dependencies (managed via uv)
└── rules.md                     # Operating safety contract and Git rules
```

---

## Quickstart

### 1. Prerequisites
- **Python 3.11+** (managed via `uv`)
- **Docker Desktop** (with WSL2 enabled on Windows) or Docker Engine on Linux

### 2. Local Infrastructure Setup
Start PostgreSQL, Redis, and MinIO:
```bash
docker compose -f infra/compose/docker-compose.yml up -d
```

### 3. Install Dependencies
```bash
uv sync
```

### 4. Apply Database Migrations & Seed Data
```bash
uv run alembic upgrade head
uv run python scripts/seed.py
```

### 5. Run API Server & Worker
```bash
# Run API server
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# In a separate terminal, run execution worker pool
uv run python -m app.workers.runner
```

---

## API Endpoints Overview

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/v1/submissions` | Submit source code for evaluation (Returns `202 Accepted`) |
| `GET` | `/v1/submissions/{id}` | Query durable status, metrics, and verdict |
| `GET` | `/v1/problems/{id}` | Retrieve problem metadata and constraints |
| `GET` | `/v1/languages` | List supported language runtimes |
| `GET` | `/health` | Healthcheck for API, DB, and Redis |
| `GET` | `/metrics` | Prometheus metrics endpoint |

---

## License
MIT
