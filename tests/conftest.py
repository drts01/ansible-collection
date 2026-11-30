"""Identify the effective test runtime and reject unsupported project dependencies."""

import pytest

from runtime import runtime_versions, validate_runtime


def pytest_sessionstart(session: pytest.Session) -> None:
    """Fail early if the installed runtime does not satisfy project constraints."""
    try:
        validate_runtime(session.config.rootpath, runtime_versions())
    except ValueError as error:
        raise pytest.UsageError(str(error)) from error


def pytest_report_header() -> str:
    """Expose effective versions in local and CI transcripts."""
    return "Runtime: " + ", ".join(f"{name}={value}" for name, value in runtime_versions().items())


@pytest.fixture(scope="session", autouse=True)
def record_runtime(record_testsuite_property) -> None:
    """Retain runtime evidence in the generated JUnit test suite."""
    for name, value in runtime_versions().items():
        record_testsuite_property(name, value)
