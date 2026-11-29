"""Guard private host-key permissions and sudo directive matching."""

import fnmatch
import re
from pathlib import Path

SECURITY_TASKS = Path(__file__).resolve().parents[2] / "roles" / "fedora_minimal" / "tasks" / "security.yml"


def test_private_host_keys_use_remote_discovery() -> None:
    """Reject controller globbing and never apply private-key modes to public keys."""
    source = SECURITY_TASKS.read_text(encoding="utf-8")
    assert "ansible.builtin.find:" in source
    assert "paths: /etc/ssh" in source
    pattern = re.search(r"patterns: ['\"]?(ssh_host_\*_key)['\"]?", source)
    assert pattern is not None
    assert fnmatch.fnmatchcase("ssh_host_ed25519_key", pattern[1])
    assert not fnmatch.fnmatchcase("ssh_host_ed25519_key.pub", pattern[1])
    assert "file_type: file" in source
    assert "recurse: false" in source
    assert "register: fedora_minimal__ssh_host_keys" in source
    assert "path: '{{ item.path }}'" in source
    assert "loop: '{{ fedora_minimal__ssh_host_keys.files }}'" in source
    assert "path: /etc/ssh/ssh_host_*_key" not in source
    assert "fileglob" not in source


def test_sudo_regexps_match_existing_defaults() -> None:
    """Exercise the literal plain-YAML regexps against existing sudo directives."""
    source = SECURITY_TASKS.read_text(encoding="utf-8")
    patterns = re.findall(r"^    regexp: (\^Defaults[^\n]+)$", source, re.MULTILINE)
    assert len(patterns) == 3
    for pattern, option in zip(patterns, ("use_pty", "env_reset", "timestamp_timeout"), strict=True):
        assert re.search(pattern, f"Defaults {option}=15"), pattern
        assert re.search(pattern, f"Defaults\t{option}"), pattern
        assert not re.search(pattern, f"# Defaults {option}"), pattern
