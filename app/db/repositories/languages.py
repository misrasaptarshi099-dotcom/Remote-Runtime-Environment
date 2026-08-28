"""Language repository for database queries."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models.language import Language
from app.db.models.language_version import LanguageVersion


class LanguageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_active(self) -> list[Language]:
        """List all languages and their active versions."""
        stmt = select(Language).options(selectinload(Language.versions)).order_by(Language.code)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_code(self, code: str) -> Language | None:
        """Get language by code string."""
        stmt = (
            select(Language).options(selectinload(Language.versions)).where(Language.code == code)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_version_by_id(self, version_id: int) -> LanguageVersion | None:
        """Get language version by ID."""
        stmt = (
            select(LanguageVersion)
            .options(selectinload(LanguageVersion.language))
            .where(LanguageVersion.id == version_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_default_version(self, language_code: str) -> LanguageVersion | None:
        """Get the primary active version for a given language code."""
        stmt = (
            select(LanguageVersion)
            .join(Language, Language.id == LanguageVersion.language_id)
            .where(
                Language.code == language_code,
                LanguageVersion.active.is_(True),
            )
            .order_by(LanguageVersion.id.desc())
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()
