"""Application configuration settings using Pydantic BaseSettings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    PROJECT_NAME: str = "Remote Runtime Environment"
    VERSION: str = "0.1.0"
    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"

    # API Server
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    API_WORKERS: int = 4

    # PostgreSQL Database
    DATABASE_URL: str = Field(
        default="postgresql+psycopg://rre_user:rre_secret@localhost:5432/rre_db",
        description="Async PostgreSQL connection URL with psycopg driver",
    )
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30

    # Redis Streams Queue
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_STREAM_KEY: str = "rre:submissions:stream"
    REDIS_CONSUMER_GROUP: str = "rre:worker_group"
    REDIS_MAX_CONNECTIONS: int = 50

    # Object Storage (Local or S3/MinIO)
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    LOCAL_STORAGE_DIR: str = "./storage_data"
    S3_ENDPOINT_URL: str | None = "http://localhost:9000"
    S3_ACCESS_KEY: str | None = "minioadmin"
    S3_SECRET_KEY: str | None = "minioadmin"
    S3_BUCKET_NAME: str = "rre-artifacts"
    S3_REGION: str = "us-east-1"

    # Worker & Multi-Core Execution
    WORKER_CONCURRENCY: int = 4
    WORKER_CPU_CORES_AVAILABLE: str = "0,1,2,3"  # Comma-separated core IDs
    ENABLE_CPU_PINNING: bool = True
    DOCKER_BASE_URL: str = (
        "npipe:////./pipe/docker_engine"  # "unix:///var/run/docker.sock" on Linux
    )

    # Sandbox Defaults & Hard Limits
    SANDBOX_DEFAULT_TIME_LIMIT_MS: int = 2000
    SANDBOX_DEFAULT_MEMORY_LIMIT_MB: int = 256
    SANDBOX_DEFAULT_PID_LIMIT: int = 64
    SANDBOX_DEFAULT_OUTPUT_LIMIT_BYTES: int = 2 * 1024 * 1024  # 2MB
    SANDBOX_WALL_CLOCK_TIMEOUT_MULTIPLIER: float = 1.5
    SANDBOX_WALL_CLOCK_GRACE_PERIOD_S: float = 1.0

    # Admission Control & Security
    RATE_LIMIT_PER_MINUTE: int = 60
    MAX_SUBMISSION_SOURCE_BYTES: int = 128 * 1024  # 128KB


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings singleton."""
    return Settings()
