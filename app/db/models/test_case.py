"""TestCase entity model."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base


class TestCase(Base):
    __tablename__ = "test_cases"
    __table_args__ = (
        UniqueConstraint(
            "problem_id", "version", "case_no", name="uq_test_case_problem_version_no"
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )
    problem_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("problems.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_no: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    input_object_key: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
    )
    expected_object_key: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
    )
    is_hidden: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    version: Mapped[int] = mapped_column(
        BigInteger,
        default=1,
        nullable=False,
    )

    # Relationships
    problem: Mapped["Problem"] = relationship(
        "Problem",
        back_populates="test_cases",
        lazy="raise",
    )
    results: Mapped[list["TestCaseResult"]] = relationship(
        "TestCaseResult",
        back_populates="test_case",
        lazy="raise",
    )
