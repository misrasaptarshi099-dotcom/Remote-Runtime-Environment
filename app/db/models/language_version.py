"""LanguageVersion entity model."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    ForeignKey,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base


class LanguageVersion(Base):
    __tablename__ = "language_versions"
    __table_args__ = (
        UniqueConstraint("language_id", "version", name="uq_language_version"),
        UniqueConstraint("image_digest", name="uq_language_version_digest"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )
    language_id: Mapped[int] = mapped_column(
        SmallInteger,
        ForeignKey("languages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    runtime_image: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    image_digest: Mapped[str] = mapped_column(
        String(71),
        nullable=False,
    )
    active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    # Relationships
    language: Mapped["Language"] = relationship(
        "Language",
        back_populates="versions",
        lazy="raise",
    )
    submissions: Mapped[list["Submission"]] = relationship(
        "Submission",
        back_populates="language_version",
        lazy="raise",
    )
