"""Guard persistence-only sysctl configuration for shared-kernel fixtures."""

from pathlib import Path

import pytest
import yaml
from ansible.plugins.filter.core import to_bool
from jinja2.nativetypes import NativeEnvironment

SECURITY_TASKS = Path(__file__).resolve().parents[2] / "roles" / "fedora_minimal" / "tasks" / "security.yml"


@pytest.mark.parametrize("apply_live", [True, False, "true", "false"])
def test_kernel_sysctl_persists_without_live_application_when_disabled(apply_live: bool | str) -> None:
    """Verify module arguments only; do not exercise live kernel application."""
    tasks = yaml.safe_load(SECURITY_TASKS.read_text(encoding="utf-8"))
    task = next(task for task in tasks if "ansible.posix.sysctl" in task)
    options = task["ansible.posix.sysctl"]
    assert options["name"] == "kernel.core_pattern"
    assert options["value"] == "|/bin/false"
    assert options["state"] == "present"
    assert "when" not in task, "Persist the configuration even when live application is disabled"
    expression = "{{ fedora_minimal_security_apply_kernel_sysctl | bool }}"
    assert options["sysctl_set"] == expression
    assert options["reload"] == expression
    environment = NativeEnvironment()
    environment.filters["bool"] = to_bool
    for option in ("sysctl_set", "reload"):
        rendered = environment.from_string(options[option]).render(
            fedora_minimal_security_apply_kernel_sysctl=apply_live
        )
        assert rendered is to_bool(apply_live)
