"""Submission entity model."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base


class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'RETRYING', 'FINISHED', 'SYSTEM_ERROR')",
            name="chk_submission_status",
        ),
        CheckConstraint(
            "verdict IS NULL OR verdict IN ('ACCEPTED', 'WRONG_ANSWER', 'COMPILE_ERROR', 'RUNTIME_ERROR', 'TIME_LIMIT', 'MEMORY_LIMIT', 'OUTPUT_LIMIT', 'SYSTEM_ERROR')",
            name="chk_submission_verdict",
        ),
        CheckConstraint("attempt_count >= 0", name="chk_submission_attempt_count"),
        Index("idx_submissions_user_created", "user_id", "created_at"),
        Index("idx_submissions_problem_created", "problem_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    problem_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("problems.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    language_version_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("language_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="QUEUED",
        index=True,
    )
    verdict: Mapped[str | None] = mapped_column(
        String(24),
        nullable=True,
    )
    source_object_key: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    user: Mapped["User"] = relationship(
        "User",
        back_populates="submissions",
        lazy="raise",
    )
    problem: Mapped["Problem"] = relationship(
        "Problem",
        back_populates="submissions",
        lazy="raise",
    )
    language_version: Mapped["LanguageVersion"] = relationship(
        "LanguageVersion",
        back_populates="submissions",
        lazy="raise",
    )
    test_case_results: Mapped[list["TestCaseResult"]] = relationship(
        "TestCaseResult",
        back_populates="submission",
        cascade="all, delete-orphan",
        lazy="raise",
    )
    execution_summary: Mapped["ExecutionSummary | None"] = relationship(
        "ExecutionSummary",
        back_populates="submission",
        uselist=False,
        cascade="all, delete-orphan",
        lazy="raise",
    )
