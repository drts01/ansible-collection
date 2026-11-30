"""Guard mandatory package prerequisites and capability tags."""

import ast
import re
from pathlib import Path

ROLE = Path(__file__).resolve().parents[2] / "roles" / "fedora_minimal"


def test_mandatory_packages_survive_overrides() -> None:
    """Keep role prerequisites even when callers replace the configurable list."""
    source = (ROLE / "tasks" / "packages.yml").read_text(encoding="utf-8")
    mandatory = re.search(r"\+ (\[[^\]]+\])", source)
    assert mandatory is not None, "Append mandatory packages to the configurable package list"
    packages = ast.literal_eval(mandatory[1])
    assert set(packages) == {"openssh-server", "chrony", "rsyslog", "sudo", "aide", "procps-ng"}
    assert "fedora_minimal_packages_install +" in source
    assert "| unique" in source
    for override in ([], ["curl"], ["aide", "sudo"]):
        combined = list(dict.fromkeys(override + packages))
        assert set(packages) <= set(combined)
        assert len(combined) == len(set(combined))


def test_package_prerequisites_run_for_each_capability_tag() -> None:
    """Make tagged runs install the same prerequisites as a complete run."""
    source = (ROLE / "tasks" / "main.yml").read_text(encoding="utf-8")
    package_import = source.split("\n- name:")[1]
    assert "ansible.builtin.import_tasks: packages.yml" in package_import
    for tag in ("packages", "ssh", "services", "security"):
        assert f"    - {tag}\n" in package_import
