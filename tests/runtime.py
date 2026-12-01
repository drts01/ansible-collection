"""Identify and validate the effective runtime for pytest and Molecule."""

import platform
import sys
import tomllib
from importlib.metadata import version
from pathlib import Path  # noqa: TC003 - Ansible sanity checks annotations as Python 3.13.

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet


def runtime_versions() -> dict[str, str]:
    """Describe the running interpreter rather than inferring versions from environment names."""
    return {
        "python": platform.python_version(),
        "executable": sys.executable,
        "ansible-core": version("ansible-core"),
    }


def validate_runtime(root: Path, versions: dict[str, str]) -> None:
    """Reject installed runtimes outside the project's declared constraints."""
    project = tomllib.loads((root / "pyproject.toml").read_text())["project"]
    requirements = {"python": SpecifierSet(project["requires-python"])}
    for dependency in project["dependencies"]:
        requirement = Requirement(dependency)
        if requirement.name == "ansible-core":
            requirements["ansible-core"] = requirement.specifier
    for name, constraint in requirements.items():
        if versions[name] not in constraint:
            message = f"{name} {versions[name]} does not satisfy project requirement {constraint}"
            raise ValueError(message)
