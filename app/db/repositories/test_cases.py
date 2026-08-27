"""TestCase repository for retrieving test inputs and expected outputs."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.test_case import TestCase


class TestCaseRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_by_problem(self, problem_id: int, version: int = 1) -> list[TestCase]:
        """List all test cases for a problem ordered by case number."""
        stmt = (
            select(TestCase)
            .where(
                TestCase.problem_id == problem_id,
                TestCase.version == version,
            )
            .order_by(TestCase.case_no)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create(
        self,
        problem_id: int,
        case_no: int,
        input_object_key: str,
        expected_object_key: str,
        is_hidden: bool = True,
        version: int = 1,
    ) -> TestCase:
        """Create a new testcase row."""
        test_case = TestCase(
            problem_id=problem_id,
            case_no=case_no,
            input_object_key=input_object_key,
            expected_object_key=expected_object_key,
            is_hidden=is_hidden,
            version=version,
        )
        self.session.add(test_case)
        await self.session.flush()
        return test_case
