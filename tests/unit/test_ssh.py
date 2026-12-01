"""Exercise the rendered Fedora SSH policy and its pre-change safety guards."""

import runpy
from pathlib import Path

import pytest
import yaml
from jinja2 import Environment, StrictUndefined

ROLE = Path(__file__).resolve().parents[2] / "roles" / "fedora_minimal"


def render_policy(**overrides: object) -> str:
    """Render without gathered facts, just as a facts-disabled caller would."""
    defaults = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
    defaults.update(overrides)
    environment = Environment(undefined=StrictUndefined, autoescape=True, trim_blocks=True, keep_trailing_newline=True)
    environment.filters["ternary"] = lambda value, yes, no: yes if value else no
    return environment.from_string((ROLE / "templates/sshd_config.j2").read_text()).render(defaults)


def test_ssh_policy_is_stable_without_facts() -> None:
    """Identical desired settings must not cause a new SSH restart."""
    policy = render_policy()
    assert policy == render_policy()
    assert "ansible_date_time" not in policy
    assert "Subsystem sftp internal-sftp\n" in policy
    assert "AllowGroups" not in policy
    assert "AllowUsers" not in policy
    assert "PermitRootLogin no\n" in policy
    assert "PasswordAuthentication no\n" in policy


def test_vendor_crypto_policy_remains_included() -> None:
    """Leave algorithm selection to Fedora rather than duplicating a weaker list."""
    policy = render_policy()
    assert "Include /etc/ssh/sshd_config.d/*.conf\n" in policy
    for directive in ("MACs", "KexAlgorithms", "Ciphers", "Protocol", "RSAAuthentication"):
        assert not any(line.startswith(directive + " ") for line in policy.splitlines())


def test_explicit_groups_and_authentication_overrides() -> None:
    """Render the requested access policy without joining adjacent directives."""
    policy = render_policy(
        fedora_minimal_ssh_allowed_groups=["operations", "wheel"],
        fedora_minimal_ssh_permit_root_login=True,
        fedora_minimal_ssh_password_authentication=True,
    )
    assert "AllowGroups operations wheel\n" in policy
    assert "PermitRootLogin yes\n" in policy
    assert "PasswordAuthentication yes\n" in policy


@pytest.mark.parametrize(
    ("user", "permit_root", "password", "permit_password", "port", "groups", "memberships", "safe"),
    [
        ("operator", False, False, False, 22, [], [], True),
        ("root", False, False, False, 22, [], [], False),
        ("root", True, False, False, 22, [], [], True),
        ("operator", False, True, False, 22, [], [], False),
        ("operator", False, True, True, 22, [], [], True),
        ("operator", False, False, False, 2222, [], [], False),
        ("operator", False, False, False, 22, ["wheel"], ["operator"], False),
        ("operator", False, False, False, 22, ["operations"], ["operations"], True),
    ],
)
def test_remote_access_guard(*, user, permit_root, password, permit_password, port, groups, memberships, safe) -> None:
    """Evaluate the actual task assertions against representative remote sessions."""
    tasks = yaml.safe_load((ROLE / "tasks/ssh.yml").read_text())
    guard_block = next(task for task in tasks if task["name"] == "ssh | Inspect and guard the remote login")
    guard = next(
        task["ansible.builtin.assert"]
        for task in guard_block["block"]
        if task["name"] == "ssh | Guard the current remote connection"
    )
    environment = Environment(undefined=StrictUndefined, autoescape=True)
    environment.filters["bool"] = bool
    environment.filters["intersect"] = lambda left, right: list(set(left).intersection(right))
    context = {
        "fedora_minimal__ssh_login": {"stdout": user},
        "fedora_minimal__ssh_groups": {"stdout": " ".join(memberships)},
        "fedora_minimal_ssh_permit_root_login": permit_root,
        "fedora_minimal_ssh_password_authentication": permit_password,
        "fedora_minimal_ssh_allowed_groups": groups,
        "fedora_minimal_ssh_port": port,
        "ansible_port": 22,
        "fedora_minimal__ssh_connection": {"password_supplied": password},
    }
    assert guard_block["vars"]["ansible_become"] is False
    assert any("drts.casc.ssh_connection_info" in task for task in guard_block["block"])
    assert all(bool(environment.compile_expression(condition)(context)) for condition in guard["that"]) is safe
    template_index = next(index for index, task in enumerate(tasks) if "ansible.builtin.template" in task)
    assert tasks.index(guard_block) < template_index


@pytest.mark.parametrize("directive", ["AllowGroups wheel", "allowgroups=wheel", "AllowGroups = wheel"])
@pytest.mark.parametrize("filename", ["nested.conf", "policy#local.conf", "#policy.conf"])
@pytest.mark.parametrize("quoted", [False, True])
def test_nested_conditional_groups_are_rejected(tmp_path: Path, directive: str, filename: str, quoted: bool) -> None:
    """Reject conflicting groups even in nested, currently inactive Match blocks."""
    check = runpy.run_path(str(ROLE / "files/check_ssh_includes.py"))["check_includes"]
    nested = tmp_path / filename
    nested.write_text(f"Match User outsider\n    {directive}\n")
    outer = tmp_path / "vendor.conf"
    include = f'"{nested}"' if quoted else str(nested)
    outer.write_text(f"Include {include}\n")
    with pytest.raises(ValueError, match="Consolidate included AllowGroups"):
        check([str(outer)])


def test_vendor_crypto_includes_and_cycles_are_safe(tmp_path: Path) -> None:
    """Keep vendor crypto settings; stop revisiting files in cyclic include trees."""
    check = runpy.run_path(str(ROLE / "files/check_ssh_includes.py"))["check_includes"]
    config = tmp_path / "crypto.conf"
    config.write_text(f"# AllowGroups ignored\nCiphers aes256-ctr\nInclude {config}\n")
    check([str(config)])
    with pytest.raises(ValueError, match="dynamic paths"):
        check(["~/unknown.conf"])
    tasks = yaml.safe_load((ROLE / "tasks/ssh.yml").read_text())
    guard = next(task for task in tasks if "ansible.builtin.script" in task)
    assert guard["check_mode"] is False
    assert tasks.index(guard) < next(index for index, task in enumerate(tasks) if "ansible.builtin.template" in task)
