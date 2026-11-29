"""Guard the shared Molecule lifecycle without starting containers."""

from pathlib import Path

import yaml

MOLECULE = Path(__file__).resolve().parents[2] / "extensions" / "molecule"


def test_fixture_bootstraps_systemd_before_start() -> None:
    """Build the init executable and Ansible dependencies before creating instances."""
    tasks = yaml.safe_load((MOLECULE / "default/create.yml").read_text())[0]["tasks"]
    modules = [
        next(key for key in task if key.startswith("containers.podman."))
        for task in tasks
        if any(key.startswith("containers.podman.") for key in task)
    ]
    assert modules.index("containers.podman.podman_image") < modules.index("containers.podman.podman_container")
    build = next(task["containers.podman.podman_image"] for task in tasks if "containers.podman.podman_image" in task)
    assert build["build"]["file"] == "{{ playbook_dir }}/Containerfile"
    assert build["force"] is True
    containerfile = (MOLECULE / "default/Containerfile").read_text()
    assert "FROM registry.fedoraproject.org/fedora:43" in containerfile
    for package in ("systemd", "python3", "python3-dnf", "sudo", "bash", "iproute"):
        assert package in containerfile
    assert 'CMD ["/sbin/init"]' in containerfile
    # Leave role-owned capabilities absent so package installation is exercised.
    for package in (
        "openssh-server",
        "chrony ",
        "rsyslog",
        "aide",
        "vim-enhanced",
        "git",
    ):
        assert package not in containerfile
    assert "podman_container_exec" not in (MOLECULE / "default/create.yml").read_text()


def test_fixture_runs_real_init_without_privileged_mode() -> None:
    """Use Podman's systemd integration rather than a fake long-lived process."""
    source = (MOLECULE / "default/create.yml").read_text()
    tasks = yaml.safe_load(source)[0]["tasks"]
    container = next(
        task["containers.podman.podman_container"] for task in tasks if "containers.podman.podman_container" in task
    )
    assert container["command"] == "/sbin/init"
    assert container["systemd"] == "always"
    assert not container.get("privileged", False)
    assert container["cgroupns"] == "private"
    assert isinstance(container["tmpfs"], dict)
    assert {entry.split(":")[0] for entry in container["tmpfs"]} >= {
        "/run",
        "/tmp",
        "/run/lock",
    }
    assert "SYS_ADMIN" not in source
    assert "sleep" not in source
    assert "# privileged:" not in source


def test_fixture_polls_systemd_readiness() -> None:
    """Accept settled degraded containers, but never starting or offline systems."""
    plays = yaml.safe_load((MOLECULE / "default/create.yml").read_text())
    tasks = [task for play in plays for task in play["tasks"]]
    readiness = next(
        task for task in tasks if task.get("ansible.builtin.command", {}).get("cmd") == "systemctl is-system-running"
    )
    assert readiness["changed_when"] is False
    assert readiness["failed_when"] is False  # systemctl returns 1 for degraded.
    assert readiness["retries"] > 1
    assert "['running', 'degraded']" in readiness["until"]
    containerfile = (MOLECULE / "default/Containerfile").read_text()
    assert "/chronyd.service.d" in containerfile
    assert "/usr/sbin/chronyd -n -x" in containerfile
    assert "'ConditionCapability='" in containerfile
    assert "CAP_SYS_TIME" in containerfile


def test_lifecycle_cleans_and_removes_instances() -> None:
    """Share real cleanup and remove, rather than merely stop, old instances."""
    config = yaml.safe_load((MOLECULE / "config.yml").read_text())
    assert config["ansible"]["playbooks"]["cleanup"].endswith("/default/cleanup.yml")
    assert config["scenario"]["test_sequence"][-3:] == ["verify", "cleanup", "destroy"]
    destroy = yaml.safe_load((MOLECULE / "default/destroy.yml").read_text())[0]["tasks"]
    removal = next(task for task in destroy if "containers.podman.podman_container" in task)
    assert removal["containers.podman.podman_container"]["state"] == "absent"
    assert "when" not in removal
    cleanup = (MOLECULE / "default/cleanup.yml").read_text()
    assert "state: absent" in cleanup
    assert "failed_when: false" not in cleanup
