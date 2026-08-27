"""TestCaseResult entity model."""

import uuid

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base


class TestCaseResult(Base):
    __tablename__ = "test_case_results"
    __table_args__ = (
        CheckConstraint("stdout_bytes >= 0", name="chk_test_case_stdout_bytes"),
        CheckConstraint("stderr_bytes >= 0", name="chk_test_case_stderr_bytes"),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("submissions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    test_case_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("test_cases.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    verdict: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
    )
    execution_time_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    memory_kb: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    stdout_bytes: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        nullable=False,
    )
    stderr_bytes: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        nullable=False,
    )

    # Relationships
    submission: Mapped["Submission"] = relationship(
        "Submission",
        back_populates="test_case_results",
        lazy="raise",
    )
    test_case: Mapped["TestCase"] = relationship(
        "TestCase",
        back_populates="results",
        lazy="raise",
    )
