"""Regressions for source-checkout coverage and tox configuration."""

import importlib.util
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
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


def load_runtime_plugin():
    """Load runtime hooks without installing a second pytest plugin instance."""
    spec = importlib.util.spec_from_file_location("runtime_hooks", ROOT / "tests/conftest.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(("python", "ansible"), [("3.13.9", "2.22.0"), ("3.14.4", "2.20.3")])
def test_runtime_rejects_incompatible_versions(python, ansible):
    """Do not label an incompatible runtime as validation of project requirements."""
    plugin = load_runtime_plugin()
    with (
        patch.object(plugin, "runtime_versions", return_value={"python": python, "ansible-core": ansible}),
        pytest.raises(pytest.UsageError, match="does not satisfy"),
    ):
        plugin.pytest_sessionstart(SimpleNamespace(config=SimpleNamespace(rootpath=ROOT)))


def test_runtime_metadata_is_reported():
    """Retain the actual interpreter and Ansible version in the header and JUnit."""
    plugin = load_runtime_plugin()
    versions = plugin.runtime_versions()
    assert versions["python"]
    assert versions["ansible-core"]
    assert versions["executable"] == sys.executable
    assert versions["ansible-core"] in plugin.pytest_report_header()
    properties = {}
    plugin.record_runtime.__wrapped__(lambda name, value: properties.update({name: value}))
    assert properties == versions
