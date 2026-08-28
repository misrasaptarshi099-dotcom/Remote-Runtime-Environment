"""Language entity model."""

from sqlalchemy import SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base


class Language(Base):
    __tablename__ = "languages"

    id: Mapped[int] = mapped_column(
        SmallInteger,
        primary_key=True,
        autoincrement=True,
    )
    code: Mapped[str] = mapped_column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
    )

    # Relationships
    versions: Mapped[list["LanguageVersion"]] = relationship(
        "LanguageVersion",
        back_populates="language",
        cascade="all, delete-orphan",
        lazy="raise",
    )
