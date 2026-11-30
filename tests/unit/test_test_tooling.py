"""Regressions for source-checkout coverage and tox configuration."""

import tomllib
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[2]


def test_source_coverage_and_tox_configuration() -> None:
    """Keep source coverage, report paths, and tox dependencies aligned."""
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    options = config["tool"]["pytest"]["ini_options"]["addopts"]
    assert "--cov=plugins" in options
    assert "--cov-report=html:tests/output/coverage/html" in options
    assert "--cov-report=xml:tests/output/coverage/coverage.xml" in options
    tox = tomllib.loads((ROOT / "tox.toml").read_text())
    assert "ANSIBLE_*" in tox["env_run_base"]["pass_env"]
    assert "pass_env" not in tox["tox"]
    assert tox["env"]["lint"]["dependency_groups"] == ["lint"]
    assert tox["env"]["lint"]["commands"][0][0] == "ansible-lint"
    assert tox["env"]["coverage"]["commands"] == [["pytest", "tests/unit/"]]
    build = {Requirement(value).name for value in config["dependency-groups"]["build"]}
    plugins = {Requirement(value).name for value in tox["tox"]["requires"]} - {"tox"}
    assert plugins <= build
    assert tox["env_run_base"]["dependency_groups"] == ["dev"]
