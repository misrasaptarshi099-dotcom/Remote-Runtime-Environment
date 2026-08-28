"""Initial BCNF Schema for Remote Runtime Environment

Revision ID: 001_initial_bcnf
Revises: None
Create Date: 2026-08-28 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "001_initial_bcnf"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. users
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("external_ref", sa.String(128), nullable=False, unique=True),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    op.create_index("idx_users_external_ref", "users", ["external_ref"])

    # 2. contests
    op.create_table(
        "contests",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="DRAFT"),
        sa.CheckConstraint("ends_at > starts_at", name="chk_contest_dates"),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'SCHEDULED', 'LIVE', 'ENDED', 'ARCHIVED')",
            name="chk_contest_status",
        ),
    )

    # 3. languages
    op.create_table(
        "languages",
        sa.Column("id", sa.SmallInteger(), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(32), nullable=False, unique=True),
        sa.Column("name", sa.String(80), nullable=False),
    )
    op.create_index("idx_languages_code", "languages", ["code"])

    # 4. language_versions
    op.create_table(
        "language_versions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "language_id",
            sa.SmallInteger(),
            sa.ForeignKey("languages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("runtime_image", sa.String(255), nullable=False),
        sa.Column("image_digest", sa.String(71), nullable=False, unique=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="true"),
        sa.UniqueConstraint("language_id", "version", name="uq_language_version"),
    )
    op.create_index("idx_language_versions_lang_id", "language_versions", ["language_id"])

    # 5. problems
    op.create_table(
        "problems",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "contest_id",
            sa.BigInteger(),
            sa.ForeignKey("contests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("time_limit_ms", sa.Integer(), nullable=False, server_default="2000"),
        sa.Column("memory_limit_mb", sa.Integer(), nullable=False, server_default="256"),
        sa.Column("output_limit_bytes", sa.Integer(), nullable=False, server_default="2097152"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.UniqueConstraint("contest_id", "code", name="uq_problem_contest_code"),
        sa.CheckConstraint("time_limit_ms > 0", name="chk_problem_time_limit"),
        sa.CheckConstraint("memory_limit_mb > 0", name="chk_problem_memory_limit"),
        sa.CheckConstraint("output_limit_bytes > 0", name="chk_problem_output_limit"),
    )
    op.create_index("idx_problems_contest_id", "problems", ["contest_id"])

    # 6. test_cases
    op.create_table(
        "test_cases",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "problem_id",
            sa.BigInteger(),
            sa.ForeignKey("problems.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("case_no", sa.Integer(), nullable=False),
        sa.Column("input_object_key", sa.String(512), nullable=False),
        sa.Column("expected_object_key", sa.String(512), nullable=False),
        sa.Column("is_hidden", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("version", sa.BigInteger(), nullable=False, server_default="1"),
        sa.UniqueConstraint(
            "problem_id", "version", "case_no", name="uq_test_case_problem_version_no"
        ),
    )
    op.create_index("idx_test_cases_problem_id", "test_cases", ["problem_id"])

    # 7. submissions
    op.create_table(
        "submissions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "problem_id",
            sa.BigInteger(),
            sa.ForeignKey("problems.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "language_version_id",
            sa.BigInteger(),
            sa.ForeignKey("language_versions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(20), nullable=False, server_default="QUEUED"),
        sa.Column("verdict", sa.String(24), nullable=True),
        sa.Column("source_object_key", sa.String(512), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'RETRYING', 'FINISHED', 'SYSTEM_ERROR')",
            name="chk_submission_status",
        ),
        sa.CheckConstraint(
            "verdict IS NULL OR verdict IN ('ACCEPTED', 'WRONG_ANSWER', 'COMPILE_ERROR', 'RUNTIME_ERROR', 'TIME_LIMIT', 'MEMORY_LIMIT', 'OUTPUT_LIMIT', 'SYSTEM_ERROR')",
            name="chk_submission_verdict",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="chk_submission_attempt_count"),
    )
    op.create_index("idx_submissions_user_created", "submissions", ["user_id", "created_at"])
    op.create_index("idx_submissions_problem_created", "submissions", ["problem_id", "created_at"])
    op.create_index("idx_submissions_status", "submissions", ["status"])

    # 8. test_case_results
    op.create_table(
        "test_case_results",
        sa.Column(
            "submission_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("submissions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "test_case_id",
            sa.BigInteger(),
            sa.ForeignKey("test_cases.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("verdict", sa.String(24), nullable=False),
        sa.Column("execution_time_ms", sa.Integer(), nullable=True),
        sa.Column("memory_kb", sa.Integer(), nullable=True),
        sa.Column("stdout_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("stderr_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.CheckConstraint("stdout_bytes >= 0", name="chk_test_case_stdout_bytes"),
        sa.CheckConstraint("stderr_bytes >= 0", name="chk_test_case_stderr_bytes"),
    )
    op.create_index("idx_test_case_results_test_case", "test_case_results", ["test_case_id"])

    # 9. execution_summaries
    op.create_table(
        "execution_summaries",
        sa.Column(
            "submission_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("submissions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("execution_time_ms", sa.Integer(), nullable=True),
        sa.Column("memory_kb", sa.Integer(), nullable=True),
        sa.Column("tests_total", sa.Integer(), nullable=False),
        sa.Column("tests_passed", sa.Integer(), nullable=False),
        sa.Column("artifact_object_key", sa.String(512), nullable=True),
        sa.CheckConstraint("tests_total >= 0", name="chk_summary_tests_total"),
        sa.CheckConstraint("tests_passed >= 0", name="chk_summary_tests_passed"),
        sa.CheckConstraint("tests_passed <= tests_total", name="chk_summary_passed_le_total"),
    )


def downgrade() -> None:
    op.drop_table("execution_summaries")
    op.drop_table("test_case_results")
    op.drop_table("submissions")
    op.drop_table("test_cases")
    op.drop_table("problems")
    op.drop_table("language_versions")
    op.drop_table("languages")
    op.drop_table("contests")
    op.drop_table("users")
