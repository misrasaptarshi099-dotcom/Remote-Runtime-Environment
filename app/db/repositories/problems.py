"""Problem repository for database operations."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models.problem import Problem


class ProblemRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, problem_id: int) -> Problem | None:
        """Get problem by primary key with test cases loaded."""
        stmt = (
            select(Problem)
            .options(selectinload(Problem.test_cases))
            .where(Problem.id == problem_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_code(self, contest_id: int, code: str) -> Problem | None:
        """Get problem by contest ID and problem code."""
        stmt = (
            select(Problem)
            .options(selectinload(Problem.test_cases))
            .where(Problem.contest_id == contest_id, Problem.code == code)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_contest(self, contest_id: int) -> list[Problem]:
        """List all problems in a contest."""
        stmt = select(Problem).where(Problem.contest_id == contest_id).order_by(Problem.code)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create(
        self,
        contest_id: int,
        code: str,
        title: str,
        time_limit_ms: int = 2000,
        memory_limit_mb: int = 256,
        output_limit_bytes: int = 2 * 1024 * 1024,
    ) -> Problem:
        """Create a new problem."""
        problem = Problem(
            contest_id=contest_id,
            code=code,
            title=title,
            time_limit_ms=time_limit_ms,
            memory_limit_mb=memory_limit_mb,
            output_limit_bytes=output_limit_bytes,
        )
        self.session.add(problem)
        await self.session.flush()
        return problem
