"""ExecutionSummary entity model."""

import uuid

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base


class ExecutionSummary(Base):
    __tablename__ = "execution_summaries"
    __table_args__ = (
        CheckConstraint("tests_total >= 0", name="chk_summary_tests_total"),
        CheckConstraint("tests_passed >= 0", name="chk_summary_tests_passed"),
        CheckConstraint("tests_passed <= tests_total", name="chk_summary_passed_le_total"),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("submissions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    execution_time_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    memory_kb: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    tests_total: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    tests_passed: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    artifact_object_key: Mapped[str | None] = mapped_column(
        String(512),
        nullable=True,
    )

    # Relationships
    submission: Mapped["Submission"] = relationship(
        "Submission",
        back_populates="execution_summary",
        lazy="raise",
    )
