"""Smoke tests for core module imports and configuration."""

from app.core.config import Settings, get_settings
from app.core.metrics import EXECUTION_DURATION_SECONDS, SUBMISSIONS_TOTAL
from app.db.models import (
    Base,
    Problem,
    Submission,
)


class TestCoreConfig:
    def test_settings_load(self) -> None:
        settings = get_settings()
        assert settings.PROJECT_NAME == "Remote Runtime Environment"
        assert settings.VERSION == "0.1.0"

    def test_settings_defaults(self) -> None:
        settings = Settings()
        assert settings.API_PORT == 8000
        assert settings.DB_POOL_SIZE == 20
        assert settings.SANDBOX_DEFAULT_PID_LIMIT == 64
        assert settings.SANDBOX_DEFAULT_OUTPUT_LIMIT_BYTES == 2 * 1024 * 1024


class TestModelsExist:
    def test_all_models_registered_on_base(self) -> None:
        table_names = set(Base.metadata.tables.keys())
        expected = {
            "users",
            "contests",
            "problems",
            "test_cases",
            "languages",
            "language_versions",
            "submissions",
            "test_case_results",
            "execution_summaries",
        }
        assert expected.issubset(table_names), f"Missing tables: {expected - table_names}"

    def test_submission_status_check_constraint(self) -> None:
        """Verify that the Submission model has a status check constraint."""
        constraints = [
            c.name for c in Submission.__table__.constraints if hasattr(c, "name") and c.name
        ]
        assert "chk_submission_status" in constraints

    def test_problem_has_unique_contest_code(self) -> None:
        """Verify the composite unique constraint on (contest_id, code)."""
        constraints = [
            c.name for c in Problem.__table__.constraints if hasattr(c, "name") and c.name
        ]
        assert "uq_problem_contest_code" in constraints


class TestMetricsExist:
    def test_submission_counter_exists(self) -> None:
        assert SUBMISSIONS_TOTAL is not None

    def test_execution_histogram_exists(self) -> None:
        assert EXECUTION_DURATION_SECONDS is not None
