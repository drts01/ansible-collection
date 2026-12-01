"""Guard AIDE baseline preservation, ordering, and execution gates."""

from pathlib import Path

import pytest
import yaml
from ansible.plugins.filter.core import to_bool
from jinja2 import StrictUndefined
from jinja2.nativetypes import NativeEnvironment

TASKS = Path(__file__).resolve().parents[2] / "roles" / "fedora_minimal" / "tasks"


def test_aide_runs_last_after_pending_handlers() -> None:
    """Capture the secured system rather than a pre-hardening snapshot."""
    source = (TASKS / "main.yml").read_text(encoding="utf-8")
    assert source.rfind("security.yml") < source.rfind("aide.yml")
    aide_import = source[source.rfind("\n- name:") :]
    assert "ansible.builtin.import_tasks: aide.yml" in aide_import
    assert "when:" not in aide_import
    assert "    - security" in aide_import
    assert "    - skip_aide_init" in aide_import
    aide = (TASKS / "aide.yml").read_text(encoding="utf-8")
    assert aide.index("ansible.builtin.meta: flush_handlers") < aide.index("cmd: aide --init")
    tasks = yaml.safe_load(aide)
    assert "when" not in tasks[0]
    for task in tasks[1:]:
        assert "fedora_minimal_security_aide_init | bool" in task["when"]
        assert "not ansible_check_mode" in task["when"]
    assert "aideinit" not in (TASKS / "security.yml").read_text(encoding="utf-8")


def test_aide_preserves_existing_baseline_and_retries_failed_initialization() -> None:
    """Gate both commands on the active database, never on a leftover candidate."""
    source = (TASKS / "aide.yml").read_text(encoding="utf-8")
    assert "ansible.builtin.stat:" in source
    assert "path: /var/lib/aide/aide.db.gz" in source
    assert "register: fedora_minimal__aide_database" in source
    tasks = yaml.safe_load(source)
    assert "not fedora_minimal__aide_database.stat.exists" in tasks[2]["when"]
    assert source.count("      ansible.builtin.command:") == 2
    assert source.count("creates: /var/lib/aide/aide.db.gz") == 2
    assert "creates: /var/lib/aide/aide.db.new" not in source
    assert "cmd: aide --init" in source
    assert "--no-clobber" in source
    assert source.index("cmd: aide --init") < source.index("--no-clobber")
    assert "- /var/lib/aide/aide.db.new.gz" in source
    assert "- /var/lib/aide/aide.db.gz" in source
    assert source.count("changed_when: true") == 2
    for bypass in ("ignore_errors:", "failed_when:", "rescue:", "always:", "ansible.builtin.shell:"):
        assert bypass not in source


@pytest.mark.parametrize(("enabled", "check_mode"), [(False, False), (False, True), (True, True)])
def test_skipped_aide_stat_does_not_require_database_facts(enabled: bool, check_mode: bool) -> None:
    """Short-circuit before accessing stat data omitted by a skipped task."""
    tasks = yaml.safe_load((TASKS / "aide.yml").read_text(encoding="utf-8"))
    environment = NativeEnvironment(undefined=StrictUndefined)
    environment.filters["bool"] = to_bool
    variables = {
        "fedora_minimal_security_aide_init": enabled,
        "ansible_check_mode": check_mode,
        "fedora_minimal__aide_database": {"skipped": True},
    }
    for task in tasks[1:]:
        assert not all(environment.compile_expression(condition)(**variables) for condition in task["when"])
