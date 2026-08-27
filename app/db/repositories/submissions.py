"""Submission repository for database transactions and queries."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models.execution_summary import ExecutionSummary
from app.db.models.language_version import LanguageVersion
from app.db.models.problem import Problem
from app.db.models.submission import Submission
from app.db.models.test_case_result import TestCaseResult


class SubmissionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        user_id: uuid.UUID,
        problem_id: int,
        language_version_id: int,
        source_object_key: str,
    ) -> Submission:
        """Create a new submission in QUEUED state."""
        submission = Submission(
            user_id=user_id,
            problem_id=problem_id,
            language_version_id=language_version_id,
            status="QUEUED",
            source_object_key=source_object_key,
            attempt_count=0,
            created_at=datetime.now(UTC),
        )
        self.session.add(submission)
        await self.session.flush()
        return submission

    async def claim_atomic(self, submission_id: uuid.UUID) -> bool:
        """
        Atomically claim a submission from QUEUED or RETRYING to RUNNING.
        Returns True if claimed by this worker, False if already claimed or finished.
        """
        now = datetime.now(UTC)
        stmt = (
            update(Submission)
            .where(
                Submission.id == submission_id,
                Submission.status.in_(["QUEUED", "RETRYING"]),
            )
            .values(
                status="RUNNING",
                started_at=func.coalesce(Submission.started_at, now),
                attempt_count=Submission.attempt_count + 1,
            )
            .returning(Submission.id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none() is not None

    async def get_by_id(self, submission_id: uuid.UUID) -> Submission | None:
        """Retrieve complete submission record with summary and test results."""
        stmt = (
            select(Submission)
            .options(
                selectinload(Submission.execution_summary),
                selectinload(Submission.test_case_results),
                selectinload(Submission.language_version),
                selectinload(Submission.problem),
            )
            .where(Submission.id == submission_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_execution_context(self, submission_id: uuid.UUID) -> dict[str, Any] | None:
        """Load minimal execution metadata required by the worker in 1 query."""
        stmt = (
            select(
                Submission.id.label("submission_id"),
                Submission.source_object_key,
                Problem.id.label("problem_id"),
                Problem.time_limit_ms,
                Problem.memory_limit_mb,
                Problem.output_limit_bytes,
                LanguageVersion.version.label("language_version"),
                LanguageVersion.runtime_image,
                LanguageVersion.image_digest,
            )
            .join(Problem, Problem.id == Submission.problem_id)
            .join(LanguageVersion, LanguageVersion.id == Submission.language_version_id)
            .where(Submission.id == submission_id)
        )
        result = await self.session.execute(stmt)
        row = result.mappings().one_or_none()
        return dict(row) if row else None

    async def finalize_submission(
        self,
        submission_id: uuid.UUID,
        verdict: str,
        execution_time_ms: int | None,
        memory_kb: int | None,
        tests_total: int,
        tests_passed: int,
        test_case_results: list[dict[str, Any]],
        artifact_object_key: str | None = None,
    ) -> None:
        """Atomically persist final verdict, execution summary, and test case results."""
        now = datetime.now(UTC)

        # 1. Update submission status and verdict
        stmt = (
            update(Submission)
            .where(Submission.id == submission_id)
            .values(
                status="FINISHED" if verdict != "SYSTEM_ERROR" else "SYSTEM_ERROR",
                verdict=verdict,
                finished_at=now,
            )
        )
        await self.session.execute(stmt)

        # 2. Add or update execution summary
        summary = ExecutionSummary(
            submission_id=submission_id,
            execution_time_ms=execution_time_ms,
            memory_kb=memory_kb,
            tests_total=tests_total,
            tests_passed=tests_passed,
            artifact_object_key=artifact_object_key,
        )
        self.session.add(summary)

        # 3. Add test case results
        for tc_res in test_case_results:
            result_row = TestCaseResult(
                submission_id=submission_id,
                test_case_id=tc_res["test_case_id"],
                verdict=tc_res["verdict"],
                execution_time_ms=tc_res.get("execution_time_ms"),
                memory_kb=tc_res.get("memory_kb"),
                stdout_bytes=tc_res.get("stdout_bytes", 0),
                stderr_bytes=tc_res.get("stderr_bytes", 0),
            )
            self.session.add(result_row)

        await self.session.flush()
