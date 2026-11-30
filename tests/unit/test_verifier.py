"""Exercise verifier contracts without executing the role or containers."""

import re
import subprocess
from pathlib import Path

import yaml

VERIFY = Path(__file__).resolve().parents[2] / "extensions/molecule/fedora_minimal/verify.yml"


def test_verifier_checks_role_packages_and_service_status() -> None:
    """Check mandatory packages and the actual systemd service-facts schema."""
    source = VERIFY.read_text()
    tasks = yaml.safe_load(source)[0]["tasks"]
    package_check = next(task for task in tasks if task["name"] == "Check required packages")
    assert set(package_check["loop"]) == {
        "vim-enhanced",
        "git",
        "curl",
        "aide",
        "openssh-server",
        "chrony",
        "rsyslog",
        "sudo",
        "procps-ng",
    }
    assert "item in ansible_facts['packages']" in package_check["ansible.builtin.assert"]["that"]
    assert "['enabled']" not in source
    for service in ("chronyd", "rsyslog"):
        assert f"['{service}.service']['status'] == 'enabled'" in source
        assert f"['{service}.service']['state'] == 'running'" in source


def test_verifier_checks_compressed_aide_database() -> None:
    """Require Fedora's active database, not a candidate or an uncompressed path."""
    tasks = yaml.safe_load(VERIFY.read_text())[0]["tasks"]
    stat = next(task["ansible.builtin.stat"] for task in tasks if task.get("register") == "aide_db_stat")
    assert stat["path"] == "/var/lib/aide/aide.db.gz"


def test_core_dump_check_accepts_spacing_and_rejects_comments() -> None:
    """Run the verifier's real grep arguments against valid and misleading lines."""
    tasks = yaml.safe_load(VERIFY.read_text())[0]["tasks"]
    task = next(task for task in tasks if task.get("register") == "core_dump_check")
    argv = task["ansible.builtin.command"]["argv"]
    assert argv[0] == "grep"
    assert argv[-1] == "/etc/security/limits.conf"
    for line in (
        "* hard core 0",
        "*                hard    core            0",
        "  *\thard\tcore\t0  ",
    ):
        assert (
            subprocess.run(  # noqa: S603 - Execute only grep arguments from the checked-in verifier.
                argv[:-1],
                input=line + "\n",
                text=True,
                capture_output=True,
                check=False,
            ).returncode
            == 0
        )
    for line in (
        "# * hard core 0",
        "   # * hard core 0",
        "* hard core 01",
        "root hard core 0",
        "* soft core 0",
    ):
        assert (
            subprocess.run(  # noqa: S603 - Execute only grep arguments from the checked-in verifier.
                argv[:-1],
                input=line + "\n",
                text=True,
                capture_output=True,
                check=False,
            ).returncode
            == 1
        )


def test_umask_check_rejects_comments_and_partial_values() -> None:
    """Exercise the actual verifier command against active and misleading umasks."""
    tasks = yaml.safe_load(VERIFY.read_text())[0]["tasks"]
    task = next(task for task in tasks if task.get("register") == "umask_profile_check")
    argv = task["ansible.builtin.command"]["argv"]
    assert argv[0] == "grep"
    assert argv[-1] == "/etc/profile"
    for line, expected in (
        ("umask 0027", 0),
        ("  umask\t0027  ", 0),
        ("umask 0027 # hardened", 0),
        ("# umask 0027", 1),
        ("  # umask 0027", 1),
        ("echo umask 0027", 1),
        ("umask 00270", 1),
        ("umask 0027#not-a-shell-comment", 1),
        ("umask 0027; umask 0000", 1),
    ):
        assert (
            subprocess.run(  # noqa: S603 - Execute only grep arguments from the checked-in verifier.
                argv[:-1],
                input=line + "\n",
                text=True,
                capture_output=True,
                check=False,
            ).returncode
            == expected
        )


def test_container_checks_persisted_sysctl_without_applying_to_host() -> None:
    """Keep host-global sysctls out of this container scenario's claimed coverage."""
    converge = yaml.safe_load(VERIFY.with_name("converge.yml").read_text())[0]
    assert converge["vars"]["fedora_minimal_security_apply_kernel_sysctl"] is False
    source = VERIFY.read_text()
    assert "live kernel" in source.lower()
    tasks = yaml.safe_load(source)[0]["tasks"]
    read = next(task for task in tasks if task.get("register") == "kernel_sysctl_config")
    assert read["ansible.builtin.slurp"]["src"] == "/etc/sysctl.conf"
    check = next(task for task in tasks if task["name"] == "Check persisted kernel core pattern")
    expression = check["ansible.builtin.assert"]["that"][0]
    assert "kernel_sysctl_config.content | b64decode" in expression
    assert "is not none" in expression
    match = re.search(r"regex_search\('([^']+)'\)", expression)
    assert match is not None
    for line in (
        "kernel.core_pattern=|/bin/false",
        "kernel.core_pattern = |/bin/false\n",
    ):
        assert re.search(match[1], line)
    for line in (
        "# kernel.core_pattern=|/bin/false",
        "kernel.core_pattern=core",
        "kernelXcore_pattern=|/bin/false",
    ):
        assert not re.search(match[1], line)
    assert "ansible.posix.sysctl:" not in source
    assert "cmd: sysctl" not in source


def test_ssh_checks_effective_configuration_and_actual_sftp_binary() -> None:
    """Reject source-only SSH checks and nonexistent external SFTP executables."""
    tasks = yaml.safe_load(VERIFY.read_text())[0]["tasks"]
    effective = next(task for task in tasks if task.get("register") == "sshd_effective_config")
    assert effective["ansible.builtin.command"]["cmd"] == "/usr/sbin/sshd -T"
    assert effective["changed_when"] is False
    assert "failed_when" not in effective
    source = VERIFY.read_text()
    assert "'permitrootlogin no' in sshd_effective_config.stdout_lines" in source
    assert "'passwordauthentication no' in sshd_effective_config.stdout_lines" in source
    assert "regex_findall('(?m)^subsystem sftp (\\S+)')" in source
    assert "sshd_sftp_commands | length == 1" in source
    sftp = next(task for task in tasks if task.get("register") == "sshd_sftp_stat")
    assert sftp["ansible.builtin.stat"]["path"] == "{{ sshd_sftp_commands[0] }}"
    assert sftp["when"] == "sshd_sftp_commands[0] != 'internal-sftp'"
    assert "sshd_sftp_stat.stat.exists" in source
    assert "sshd_sftp_stat.stat.executable" in source
    assert "sshd_sftp_stat.stat.isreg" in source
    assert 'grep "^PermitRootLogin' not in source
    assert 'grep "^PasswordAuthentication' not in source
