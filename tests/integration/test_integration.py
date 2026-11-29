"""Tests for molecule scenarios."""

# https://docs.ansible.com/projects/pytest-ansible/getting_started/#running-molecule-scenarios-using-pytest

from pathlib import Path

from pytest_ansible.molecule import MoleculeScenario


def test_integration(molecule_scenario: MoleculeScenario) -> None:
    """Run molecule for each scenario.

    Args:
        molecule_scenario: The molecule scenario object
    """
    # Collection-root cwd enables scenario discovery and the shared collection config.
    molecule_scenario.parent_directory = Path(__file__).resolve().parents[2]
    proc = molecule_scenario.test()
    assert proc.returncode == 0
