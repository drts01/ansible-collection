"""Guard the shared Molecule lifecycle without starting containers."""

import importlib.util
import os
import shutil
import signal
import subprocess
import sys
import time
import tracemalloc
from contextlib import suppress
from pathlib import Path

import pytest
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
        "/tmp",  # noqa: S108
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
    # Preserve Fedora's credential delegation; systemd user setup needs unavailable capabilities.
    assert "ExecStart=!/usr/sbin/chronyd -n -x" in containerfile
    assert "'ConditionCapability='" in containerfile
    assert "CAP_SYS_TIME" in containerfile


def test_lifecycle_cleans_and_removes_instances() -> None:
    """Share real cleanup and remove, rather than merely stop, old instances."""
    config = yaml.safe_load((MOLECULE / "config.yml").read_text())
    assert config["ansible"]["playbooks"]["cleanup"].endswith("/default/cleanup.yml")
    assert config["scenario"]["test_sequence"][-3:] == ["verify", "cleanup", "destroy"]
    destroy = yaml.safe_load((MOLECULE / "default/destroy.yml").read_text())[0]["tasks"]
    removal = next(task for task in destroy[0]["always"] if "containers.podman.podman_container" in task)
    assert removal["containers.podman.podman_container"]["state"] == "absent"
    assert "when" not in removal
    cleanup = (MOLECULE / "default/cleanup.yml").read_text()
    assert "state: absent" in cleanup
    assert "failed_when: false" not in cleanup


def test_diagnostics_precede_every_removal() -> None:
    """Cover destruction, implicit recreation, and failed startup with shared diagnostics."""
    destroy = yaml.safe_load((MOLECULE / "default/destroy.yml").read_text())[0]["tasks"]
    assert destroy[0]["block"][0]["ansible.builtin.include_tasks"] == "tasks/diagnostics.yml"
    assert destroy[0]["always"][0]["containers.podman.podman_container"]["state"] == "absent"
    create = yaml.safe_load((MOLECULE / "default/create.yml").read_text())[0]["tasks"]
    diagnostic_index = next(
        i for i, task in enumerate(create) if task.get("ansible.builtin.include_tasks") == "tasks/diagnostics.yml"
    )
    container_index = next(i for i, task in enumerate(create) if "containers.podman.podman_container" in task)
    assert diagnostic_index < container_index
    failed = yaml.safe_load((MOLECULE / "default/tasks/create-fail.yml").read_text())
    assert failed[0]["ansible.builtin.include_tasks"] == "diagnostics.yml"
    tasks = yaml.safe_load((MOLECULE / "default/tasks/diagnostics.yml").read_text())
    assert tasks[0]["failed_when"] is False
    assert tasks[0]["changed_when"] is False
    assert tasks[0]["ansible.builtin.command"]["argv"][0] == "{{ ansible_playbook_python }}"


@pytest.mark.parametrize("failure", [None, "missing", "timeout", "nonzero"])
def test_diagnostics_are_bounded_persistent_and_best_effort(tmp_path, monkeypatch, failure):
    """Persist only allowlisted bounded output and continue after runtime failures."""
    spec = importlib.util.spec_from_file_location("molecule_diagnostics", MOLECULE / "default/diagnostics.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert MOLECULE.parents[1] / "tests/output/molecule" == module.OUTPUT_ROOT
    monkeypatch.setattr(module, "OUTPUT_ROOT", tmp_path)
    calls = []

    def capture(command):
        calls.append(command)
        status = {
            None: "exit code 0",
            "missing": "FileNotFoundError",
            "timeout": "TimeoutExpired",
            "nonzero": "exit code 1",
        }[failure]
        return status, b"x" * module.OUTPUT_LIMIT

    monkeypatch.setattr(module, "_capture", capture)
    module.collect("molecule-fedora", "fedora_minimal")
    module.collect("molecule-fedora", "fedora_minimal")
    assert len(calls) == 4
    for command in calls:
        assert command[0] == "podman"
        assert command[-1] == "molecule-fedora"
        assert command[1] in {"logs", "inspect"}
        if command[1] == "logs":
            assert command[2:4] == ["--tail", "200"]
        else:
            assert command[2] == "--format"
            assert command[3] == "{{.State.Status}} {{.State.ExitCode}} {{.State.OOMKilled}}"
    artifacts = list(tmp_path.rglob("*.log"))
    assert len(artifacts) == 4
    assert all(0 < path.stat().st_size <= 66_000 for path in artifacts)
    if failure in {"missing", "timeout"}:
        expected = {"missing": "FileNotFoundError", "timeout": "TimeoutExpired"}[failure]
        assert all(expected in path.read_text() for path in artifacts)
    if failure == "nonzero":
        assert all("exit code 1" in path.read_text() for path in artifacts)


def load_diagnostics():
    """Load diagnostics independently of its CLI entry point."""
    spec = importlib.util.spec_from_file_location("molecule_diagnostics", MOLECULE / "default/diagnostics.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_diagnostic_stream_retains_only_bounded_tail(monkeypatch):
    """Stream over eight MiB from benign Python without intermediate disk or memory growth."""
    module = load_diagnostics()
    monkeypatch.setattr(module.tempfile, "TemporaryFile", lambda: pytest.fail("Unbounded temporary spool"))
    code = "import os; [os.write(1, b'x' * 65536) for _ in range(160)]; os.write(1, b'end-of-log')"
    tracemalloc.start()
    try:
        status, tail = module._capture([sys.executable, "-c", code])
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert status == "exit code 0"
    assert tail == b"x" * (module.OUTPUT_LIMIT - len(b"end-of-log")) + b"end-of-log"
    assert peak < 4 * 1024 * 1024


def test_diagnostic_deadline_kills_descendant_holding_pipe(monkeypatch):
    """Bound a pipe held open after its parent exits, kill the group, and reap the leader."""
    module = load_diagnostics()
    monkeypatch.setattr(module, "COMMAND_TIMEOUT", 1)
    real_popen = subprocess.Popen
    processes = []

    def popen(*args, **kwargs):
        assert kwargs["stdout"] == subprocess.PIPE
        assert kwargs["stderr"] == subprocess.STDOUT
        assert kwargs["start_new_session"] is True
        process = real_popen(*args, **kwargs)
        processes.append(process)
        return process

    code = (
        "import subprocess,sys; "
        "child=subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
        "print(child.pid, flush=True)"
    )
    started = time.monotonic()
    try:
        with monkeypatch.context() as scoped:
            scoped.setattr(subprocess, "Popen", popen)
            status, tail = module._capture([sys.executable, "-c", code])
        assert status == "TimeoutExpired"
        assert time.monotonic() - started < 5
        assert len(processes) == 1
        assert processes[0].returncode is not None
        assert processes[0].stdout.closed
        child_pid = tail.decode().strip()
        assert child_pid.isdigit()
        ps = shutil.which("ps")
        assert ps is not None
        state = subprocess.run(  # noqa: S603
            [ps, "-o", "stat=", "-p", child_pid],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        assert state.returncode == 1 or state.stdout.strip().startswith("Z")
    finally:
        for process in processes:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)


@pytest.mark.parametrize("failure", [FileNotFoundError, PermissionError])
def test_diagnostic_launch_failure_is_reported(monkeypatch, failure):
    """Keep missing runtime and launch errors best-effort without invoking Podman."""
    module = load_diagnostics()

    def popen(*_args, **_kwargs):
        raise failure

    monkeypatch.setattr(subprocess, "Popen", popen)
    status, tail = module._capture(["podman", "logs", "--tail", "200", "--", "molecule-fedora"])
    assert status == failure.__name__
    assert tail == b""
