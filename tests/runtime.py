"""Identify and validate the effective runtime for pytest and Molecule."""

import platform
import sys
import tomllib
from importlib.metadata import version
from typing import TYPE_CHECKING

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet

if TYPE_CHECKING:
    from pathlib import Path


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
