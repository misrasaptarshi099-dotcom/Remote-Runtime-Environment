"""Problem entity model."""

from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base


class Problem(Base):
    __tablename__ = "problems"
    __table_args__ = (
        UniqueConstraint("contest_id", "code", name="uq_problem_contest_code"),
        CheckConstraint("time_limit_ms > 0", name="chk_problem_time_limit"),
        CheckConstraint("memory_limit_mb > 0", name="chk_problem_memory_limit"),
        CheckConstraint("output_limit_bytes > 0", name="chk_problem_output_limit"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )
    contest_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("contests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )
    time_limit_ms: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=2000,
    )
    memory_limit_mb: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=256,
    )
    output_limit_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=2 * 1024 * 1024,  # 2MB
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    # Relationships
    contest: Mapped["Contest"] = relationship(
        "Contest",
        back_populates="problems",
        lazy="raise",
    )
    test_cases: Mapped[list["TestCase"]] = relationship(
        "TestCase",
        back_populates="problem",
        cascade="all, delete-orphan",
        lazy="raise",
    )
    submissions: Mapped[list["Submission"]] = relationship(
        "Submission",
        back_populates="problem",
        lazy="raise",
    )
