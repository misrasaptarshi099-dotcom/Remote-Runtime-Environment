"""Contest entity model."""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base


class Contest(Base):
    __tablename__ = "contests"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="chk_contest_dates"),
        CheckConstraint(
            "status IN ('DRAFT', 'SCHEDULED', 'LIVE', 'ENDED', 'ARCHIVED')",
            name="chk_contest_status",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )
    name: Mapped[str] = mapped_column(
        String(160),
        nullable=False,
    )
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    ends_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="DRAFT",
    )

    # Relationships
    problems: Mapped[list["Problem"]] = relationship(
        "Problem",
        back_populates="contest",
        lazy="raise",
    )
