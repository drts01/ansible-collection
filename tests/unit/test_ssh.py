"""Exercise the rendered Fedora SSH policy and its pre-change safety guards."""

import re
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
        "fedora_minimal__ssh_server_connection": {"stdout": "192.0.2.10 54321 192.0.2.20 22"},
        "fedora_minimal__ssh_connection": {"password_supplied": password},
    }
    assert guard_block["vars"]["ansible_become"] is False
    assert any("drts.casc.ssh_connection_info" in task for task in guard_block["block"])
    assert all(bool(environment.compile_expression(condition)(context)) for condition in guard["that"]) is safe
    template_index = next(index for index, task in enumerate(tasks) if "ansible.builtin.template" in task)
    assert tasks.index(guard_block) < template_index


@pytest.mark.parametrize(
    ("controller_port", "server_port", "requested_port", "safe"),
    [
        pytest.param(22, 22, 22, True, id="direct-default"),
        pytest.param(2222, 22, 22, True, id="forwarded-default"),
        pytest.param(2200, 2200, 2200, True, id="direct-nondefault"),
        pytest.param(2222, 2200, 2200, True, id="forwarded-nondefault"),
        pytest.param(22, 2200, 22, False, id="controller-matches-but-guest-does-not"),
        pytest.param(2222, 22, 2222, False, id="forwarded-port-is-not-guest-port"),
        pytest.param(2222, 2200, 2223, False, id="neither-port-matches"),
        pytest.param(None, 2200, 2200, True, id="no-controller-port-nondefault-guest"),
        pytest.param("2222", "2200", "2200", True, id="string-ports"),
    ],
)
def test_forwarded_ssh_port_is_safe(controller_port, server_port, requested_port, safe) -> None:
    """Compare policy with the guest daemon port, not the forwarded controller port."""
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
        "fedora_minimal__ssh_login": {"stdout": "operator"},
        "fedora_minimal__ssh_groups": {"stdout": "operator"},
        "fedora_minimal_ssh_permit_root_login": False,
        "fedora_minimal_ssh_password_authentication": False,
        "fedora_minimal_ssh_allowed_groups": [],
        "fedora_minimal_ssh_port": requested_port,
        "fedora_minimal__ssh_connection": {"password_supplied": False},
        "fedora_minimal__ssh_server_connection": {"stdout": f"192.0.2.10 54321 192.0.2.20 {server_port}"},
    }
    if controller_port is not None:
        context["ansible_port"] = controller_port
    assert all(bool(environment.compile_expression(condition)(context)) for condition in guard["that"]) is safe


@pytest.mark.parametrize(
    ("stdout", "valid"),
    [
        pytest.param("192.0.2.10 54321 192.0.2.20 22", True, id="default-port"),
        pytest.param("192.0.2.10 54321 192.0.2.20 2200", True, id="nondefault-port"),
        pytest.param("2001:db8::1 54321 2001:db8::2 22", True, id="ipv6"),
        pytest.param(" 192.0.2.10\t54321  192.0.2.20 22\n", True, id="whitespace"),
        pytest.param("192.0.2.10 1 192.0.2.20 65535", True, id="port-boundaries"),
        pytest.param("192.0.2.10 65535 192.0.2.20 1", True, id="reversed-port-boundaries"),
        pytest.param("192.0.2.10 00001 192.0.2.20 00022", True, id="leading-zeroes"),
        pytest.param("", False, id="absent-environment-variable"),
        pytest.param(" \t\n", False, id="empty-fields"),
        pytest.param("192.0.2.10", False, id="one-field"),
        pytest.param("192.0.2.10 54321 192.0.2.20", False, id="missing-server-port"),
        pytest.param("192.0.2.10 54321 192.0.2.20 22 extra", False, id="extra-field"),
        *[
            pytest.param(
                f"192.0.2.10 {client_port} 192.0.2.20 {server_port}",
                False,
                id=f"{field}-{label}",
            )
            for field in ("client", "server")
            for label, bad_port in (
                ("zero", "0"),
                ("too-large", "65536"),
                ("negative", "-1"),
                ("signed", "+22"),
                ("decimal", "22.5"),
                ("text", "ssh"),
                ("suffix", "22ssh"),
                ("unicode-digits", "\uff12\uff12"),
            )
            for client_port, server_port in [(bad_port, "22") if field == "client" else ("54321", bad_port)]
        ],
    ],
)
def test_server_side_ssh_connection_validation(stdout, valid) -> None:
    """Evaluate the YAML validation in order, including fail-fast field-count checks."""
    tasks = yaml.safe_load((ROLE / "tasks/ssh.yml").read_text())
    guard_block = next(task for task in tasks if task["name"] == "ssh | Inspect and guard the remote login")
    validation = next(
        task["ansible.builtin.assert"]
        for task in guard_block["block"]
        if task["name"] == "ssh | Validate the server-side SSH connection"
    )
    environment = Environment(undefined=StrictUndefined, autoescape=True)
    environment.tests["match"] = lambda value, pattern: re.match(pattern, value) is not None
    context = {"fedora_minimal__ssh_server_connection": {"stdout": stdout}}
    assert all(bool(environment.compile_expression(condition)(context)) for condition in validation["that"]) is valid


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize(
    ("connection", "selected"),
    [
        (None, True),
        ("ssh", True),
        ("paramiko", True),
        ("ansible.builtin.ssh", True),
        ("ansible.builtin.paramiko", True),
        ("local", False),
        ("ansible.builtin.local", False),
        ("community.docker.docker", False),
        ("containers.podman.podman", False),
        ("winrm", False),
    ],
)
def test_remote_login_guard_connection_selection(connection, selected, check_mode) -> None:
    """Inspect only SSH transports, including when check mode must still probe."""
    tasks = yaml.safe_load((ROLE / "tasks/ssh.yml").read_text())
    guard_block = next(task for task in tasks if task["name"] == "ssh | Inspect and guard the remote login")
    context = {"ansible_check_mode": check_mode}
    if connection is not None:
        context["ansible_connection"] = connection
    environment = Environment(undefined=StrictUndefined, autoescape=True)
    assert bool(environment.compile_expression(guard_block["when"])(context)) is selected


@pytest.mark.parametrize(
    ("name", "command", "register"),
    [
        (
            "ssh | Read the server-side SSH connection",
            {"argv": ["printenv", "SSH_CONNECTION"]},
            "fedora_minimal__ssh_server_connection",
        ),
        ("ssh | Read the unprivileged connection identity", "id -un", "fedora_minimal__ssh_login"),
        ("ssh | Read connection account groups", "id -Gn", "fedora_minimal__ssh_groups"),
    ],
)
def test_remote_login_probes_are_unprivileged_and_run_in_check_mode(name, command, register) -> None:
    """Read the original SSH session even when the caller enables become or check mode."""
    tasks = yaml.safe_load((ROLE / "tasks/ssh.yml").read_text())
    guard_block = next(task for task in tasks if task["name"] == "ssh | Inspect and guard the remote login")
    probe = next(task for task in guard_block["block"] if task["name"] == name)
    assert guard_block["vars"]["ansible_become"] is False
    assert probe["ansible.builtin.command"] == command
    assert probe["register"] == register
    assert probe["become"] is False
    assert probe["check_mode"] is False
    assert probe["changed_when"] is False


def test_server_side_ssh_connection_is_validated_before_configuration() -> None:
    """Probe and validate before the lockout guard and any daemon configuration."""
    tasks = yaml.safe_load((ROLE / "tasks/ssh.yml").read_text())
    guard_block = next(task for task in tasks if task["name"] == "ssh | Inspect and guard the remote login")
    names = [task["name"] for task in guard_block["block"]]
    validation_index = names.index("ssh | Validate the server-side SSH connection")
    guard_index = names.index("ssh | Guard the current remote connection")
    assert names.index("ssh | Read the server-side SSH connection") < validation_index < guard_index
    assert names.index("ssh | Read the unprivileged connection identity") < guard_index
    assert names.index("ssh | Read connection account groups") < guard_index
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
