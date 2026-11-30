"""Regressions for source-checkout coverage and tox configuration."""

import importlib.util
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import yaml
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


def test_python_runtime_configuration_is_aligned() -> None:
    """Prevent runtime drift across local tooling and owned workflow jobs."""
    python = (ROOT / ".python-version").read_text().strip()
    assert python == "3.15"
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert config["project"]["requires-python"] == f">={python}"
    assert f"Programming Language :: Python :: {python}" in config["project"]["classifiers"]
    tox = tomllib.loads((ROOT / "tox.toml").read_text())
    assert tox["env_run_base"]["base_python"] == [f"python{python}"]
    assert {f"py3.{minor}" for minor in range(10, 15)} <= set(tox["ansible"]["skip"])
    ruff = tomllib.loads((ROOT / config["tool"]["ruff"]["extend"]).read_text())
    assert ruff["target-version"] == f"py{python.replace('.', '')}"
    for filename in ("tests.yml", "molecule.yml"):
        workflow = yaml.safe_load((ROOT / ".github/workflows" / filename).read_text())
        for job in workflow["jobs"].values():
            if "uses" in job:
                continue
            runtimes = [
                step["with"]["python-version"]
                for step in job["steps"]
                if step.get("uses", "").startswith("actions/setup-python@")
            ]
            assert runtimes == [python], (filename, job)


def load_runtime_plugin():
    """Load runtime hooks without installing a second pytest plugin instance."""
    spec = importlib.util.spec_from_file_location("runtime_hooks", ROOT / "tests/conftest.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("python", "ansible", "rejected"),
    [("3.14.4", "2.22.0", "python 3.14.4"), ("3.15.2", "2.20.3", "ansible-core 2.20.3")],
)
def test_runtime_rejects_incompatible_versions(python, ansible, rejected):
    """Do not label an incompatible runtime as validation of project requirements."""
    plugin = load_runtime_plugin()
    with (
        patch.object(plugin, "runtime_versions", return_value={"python": python, "ansible-core": ansible}),
        pytest.raises(pytest.UsageError, match=rf"{rejected} does not satisfy"),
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


def test_locked_install_rejects_stale_project_without_rewriting_lock(tmp_path):
    """Exercise uv's real lock-consistency check using a dependency-free local project."""
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is required for the lock-consistency integration check")
    project = tmp_path / "pyproject.toml"
    project.write_text('[project]\nname = "lock-contract"\nversion = "1.0.0"\nrequires-python = ">=3.15"\n')
    command = [uv, "lock", "--offline", "--python", sys.executable]
    subprocess.run(command, cwd=tmp_path, check=True, capture_output=True, timeout=30)  # noqa: S603
    lock = tmp_path / "uv.lock"
    original = lock.read_bytes()
    project.write_text(project.read_text().replace('"1.0.0"', '"2.0.0"'))
    result = subprocess.run(  # noqa: S603
        [uv, "sync", "--locked", "--offline", "--python", sys.executable],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "lockfile" in result.stderr.lower()
    assert lock.read_bytes() == original
