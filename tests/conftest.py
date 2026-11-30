"""Identify the effective test runtime and reject unsupported project dependencies."""

import platform
import sys
import tomllib
from importlib.metadata import version

import pytest
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet


def runtime_versions() -> dict[str, str]:
    """Describe the running interpreter rather than inferring versions from environment names."""
    return {
        "python": platform.python_version(),
        "executable": sys.executable,
        "ansible-core": version("ansible-core"),
    }


def pytest_sessionstart(session: pytest.Session) -> None:
    """Fail early if the installed runtime does not satisfy project constraints."""
    project = tomllib.loads((session.config.rootpath / "pyproject.toml").read_text())["project"]
    versions = runtime_versions()
    requirements = {"python": SpecifierSet(project["requires-python"])}
    for dependency in project["dependencies"]:
        requirement = Requirement(dependency)
        if requirement.name == "ansible-core":
            requirements["ansible-core"] = requirement.specifier
    for name, constraint in requirements.items():
        if versions[name] not in constraint:
            message = f"{name} {versions[name]} does not satisfy project requirement {constraint}"
            raise pytest.UsageError(message)


def pytest_report_header() -> str:
    """Expose effective versions in local and CI transcripts."""
    return "Runtime: " + ", ".join(f"{name}={value}" for name, value in runtime_versions().items())


@pytest.fixture(scope="session", autouse=True)
def record_runtime(record_testsuite_property) -> None:
    """Retain runtime evidence in the generated JUnit test suite."""
    for name, value in runtime_versions().items():
        record_testsuite_property(name, value)
