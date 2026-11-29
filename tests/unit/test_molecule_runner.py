"""Regressions for collection-aware Molecule execution and serialization."""

import importlib.util
import sys
import tomllib
from contextlib import chdir
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def test_molecule_runs_from_collection_root() -> None:
    """Pass collection-root cwd regardless of pytest-ansible's discovered parent."""
    spec = importlib.util.spec_from_file_location(
        "integration_runner", ROOT / "tests/integration/test_integration.py"
    )
    module = importlib.util.module_from_spec(spec)
    molecule = ModuleType("pytest_ansible.molecule")
    molecule.MoleculeScenario = object
    with patch.dict(sys.modules, {"pytest_ansible.molecule": molecule}):
        spec.loader.exec_module(module)
    for name in ("default", "fedora_minimal"):
        for parent in (ROOT, ROOT / "extensions", ROOT / "extensions/molecule"):
            scenario = SimpleNamespace(name=name, parent_directory=parent)

            def run_scenario(scenario=scenario):
                assert scenario.parent_directory == ROOT
                assert (scenario.parent_directory / "galaxy.yml").is_file()
                assert (scenario.parent_directory / "extensions/molecule" / scenario.name / "molecule.yml").is_file()
                return SimpleNamespace(returncode=0)

            scenario.test = run_scenario
            module.test_integration(scenario)


def test_shared_scenarios_run_serially() -> None:
    """Prevent xdist workers from racing over shared scenario resources."""
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    options = config["tool"]["pytest"]["ini_options"]["addopts"]
    assert not any(option.startswith(("-n", "--numprocesses")) for option in options)


def test_molecule_loads_shared_config_for_both_scenarios() -> None:
    """Exercise real Molecule discovery and config merging, without running actions."""
    import pytest

    pytest.importorskip("molecule")
    from molecule import util
    from molecule.command.base import get_configs

    with chdir(ROOT):
        util.get_collection_metadata.cache_clear()
        util.get_effective_molecule_glob.cache_clear()
        collection_root, metadata = util.get_collection_metadata()
        assert collection_root == ROOT
        assert metadata["namespace"] == "drts"
        assert metadata["name"] == "casc"
        base_config = util.lookup_config_file(".config/molecule/config.yml")
        assert Path(base_config) == ROOT / "extensions/molecule/config.yml"
        configs = get_configs(
            args={"base_config": [base_config]},
            command_args={"subcommand": "test"},
        )
        assert {config.scenario.name for config in configs} == {
            "default",
            "fedora_minimal",
        }
        for config in configs:
            assert Path(config.project_directory) == ROOT
            assert config.config["dependency"]["options"]["requirements-file"] == "requirements.yml"
            ansible = config.config["ansible"]
            assert Path(ansible["env"]["ANSIBLE_CONFIG"]) == ROOT / "ansible.cfg"
            assert Path(ansible["playbooks"]["create"]).resolve() == ROOT / "extensions/molecule/default/create.yml"
            inventory = ansible["executor"]["args"]["ansible_playbook"][0]
            assert (
                Path(inventory.removeprefix("--inventory=")).resolve()
                == ROOT / "extensions/molecule/default/inventory"
            )
