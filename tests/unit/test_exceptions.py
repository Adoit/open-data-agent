"""Unit tests for the exception hierarchy."""

from __future__ import annotations

import pytest

from open_data_agent.exceptions import (
    ConfigError,
    ConnectionError,
    DialectError,
    EvalFailure,
    OdaError,
    SafetyError,
    StaleDocsWarning,
)


class TestExceptionHierarchy:
    def test_all_errors_subclass_oda_error(self) -> None:
        for exc_class in (ConnectionError, SafetyError, ConfigError, DialectError, EvalFailure):
            assert issubclass(exc_class, OdaError), f"{exc_class} must subclass OdaError"

    def test_oda_error_subclasses_exception(self) -> None:
        assert issubclass(OdaError, Exception)

    def test_stale_docs_warning_subclasses_user_warning(self) -> None:
        assert issubclass(StaleDocsWarning, UserWarning)

    def test_stale_docs_warning_not_an_oda_error(self) -> None:
        assert not issubclass(StaleDocsWarning, OdaError)

    def test_connection_error_can_be_raised_and_caught(self) -> None:
        with pytest.raises(ConnectionError):
            raise ConnectionError("Cannot connect to 'my-db': timeout")

    def test_safety_error_can_be_raised_and_caught(self) -> None:
        with pytest.raises(SafetyError):
            raise SafetyError("Blocked pattern 'DROP TABLE' in SQL")

    def test_config_error_can_be_raised_and_caught(self) -> None:
        with pytest.raises(ConfigError):
            raise ConfigError("Config not found at /some/path")

    def test_dialect_error_can_be_raised_and_caught(self) -> None:
        with pytest.raises(DialectError):
            raise DialectError("Unsupported dialect: mssql")

    def test_eval_failure_can_be_raised_and_caught(self) -> None:
        with pytest.raises(EvalFailure):
            raise EvalFailure("sales-001 returned 0 rows")

    def test_catching_oda_error_catches_subclass(self) -> None:
        with pytest.raises(OdaError):
            raise SafetyError("caught as OdaError")

    def test_stale_docs_warning_can_be_issued(self) -> None:
        import warnings

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            warnings.warn("Docs are 10 days old", StaleDocsWarning, stacklevel=2)
        assert len(w) == 1
        assert issubclass(w[0].category, StaleDocsWarning)
