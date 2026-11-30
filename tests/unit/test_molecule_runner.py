"""Regressions for collection-aware Molecule execution and serialization."""

import importlib.util
import os
import shutil
import signal
import subprocess
import sys
import time
import tomllib
from contextlib import chdir, suppress
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_shared_scenarios_run_serially() -> None:
    """Prevent xdist workers from racing over shared scenario resources."""
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    options = config["tool"]["pytest"]["ini_options"]["addopts"]
    assert not any(option.startswith(("-n", "--numprocesses")) for option in options)


def test_molecule_loads_shared_config_for_both_scenarios() -> None:
    """Exercise real Molecule discovery and config merging, without running actions."""
    pytest.importorskip("molecule")
    from molecule import util  # noqa: PLC0415
    from molecule.command.base import get_configs  # noqa: PLC0415

    with chdir(ROOT):
        util.get_collection_metadata.cache_clear()
        util.get_effective_molecule_glob.cache_clear()
        collection_root, metadata = util.get_collection_metadata()
        assert collection_root == ROOT
        assert metadata["namespace"] == "drts"
        assert metadata["name"] == "casc"
        base_config = util.lookup_config_file(".config/molecule/config.yml")
        assert Path(base_config) == ROOT / "extensions/molecule/config.yml"
        configs = get_configs(
            args={"base_config": [base_config]},
            command_args={"subcommand": "test"},
        )
        assert {config.scenario.name for config in configs} == {
            "default",
            "fedora_minimal",
        }
        for config in configs:
            assert Path(config.project_directory) == ROOT
            assert config.config_data["dependency"]["options"]["requirements-file"] == "requirements.yml"
            ansible = config.config_data["ansible"]
            assert Path(ansible["env"]["ANSIBLE_CONFIG"]) == ROOT / "ansible.cfg"
            assert Path(ansible["playbooks"]["create"]).resolve() == ROOT / "extensions/molecule/default/create.yml"
            inventory = ansible["executor"]["args"]["ansible_playbook"][0]
            assert (
                Path(inventory.removeprefix("--inventory=")).resolve() == ROOT / "extensions/molecule/default/inventory"
            )
            assert config.scenario.test_sequence == [
                "dependency",
                "destroy",
                "syntax",
                "create",
                "converge",
                "idempotence",
                "side_effect",
                "verify",
                "cleanup",
                "destroy",
            ]


def load_runner():
    """Load the real runner without collecting it as an integration test."""
    spec = importlib.util.spec_from_file_location("integration_runner", ROOT / "tests/run_molecule.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("primary", "cleanup", "destroy"),
    list(product((0, 7, "error"), (0, 7, "error", "timeout"), (0, 7, "error", "timeout"))),
)
def test_failure_fallback_preserves_primary(primary, cleanup, destroy, monkeypatch, capsys):
    """Attempt destroy after every cleanup outcome without replacing the primary status."""
    runner = load_runner()
    calls = []
    processes = []
    kill_group = Mock()

    def run(command, **kwargs):
        calls.append("test")
        assert command == [sys.executable, "-m", "molecule", "test", "--workers", "1", "-s", "fedora_minimal"]
        assert kwargs == {"cwd": ROOT, "check": False, "shell": False}
        if primary == "error":
            message = "primary launch failure"
            raise OSError(message)
        return subprocess.CompletedProcess(command, primary)

    def popen(**kwargs):
        command = kwargs["args"]
        action = command[3]
        calls.append(action)
        assert command == [sys.executable, "-m", "molecule", action, "-s", "fedora_minimal"]
        assert kwargs["cwd"] == ROOT
        assert kwargs["start_new_session"] is True
        assert kwargs["shell"] is False
        outcome = {"cleanup": cleanup, "destroy": destroy}[action]
        if outcome == "error":
            message = f"{action} launch failure"
            raise OSError(message)
        results = [subprocess.TimeoutExpired(command, 120), 0] if outcome == "timeout" else [outcome, outcome]
        process = Mock(pid=100 + len(processes), wait=Mock(side_effect=results))
        processes.append(process)
        return process

    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(os, "killpg", kill_group)
    monkeypatch.delenv("MOLECULE_OPTS", raising=False)
    monkeypatch.delenv("MOLECULE_GLOB", raising=False)
    monkeypatch.setattr(subprocess, "run", run)
    assert runner.main(["-s", "fedora_minimal"]) == (1 if primary == "error" else primary)
    if primary == 0:
        assert calls == ["test"]
    else:
        assert calls == ["test", "cleanup", "destroy"]
        assert kill_group.call_args_list == [call(process.pid, signal.SIGKILL) for process in processes]
        for process in processes:
            assert process.wait.call_args_list == [call(timeout=120), call()]
        notes = capsys.readouterr().err
        for action, outcome in (("cleanup", cleanup), ("destroy", destroy)):
            if outcome != 0:
                assert action in notes
            if outcome == "timeout":
                assert "TimeoutExpired" in notes


@pytest.mark.parametrize(
    "options",
    [
        "--workers=2",
        "--workers 2",
        "--parallel",
        "--no-parallel",
        "--shared-state",
        "--destroy never",
        "--",
        "-s missing",
    ],
)
def test_reject_unsafe_options(options):
    """Reject unknown scenarios and lifecycle/concurrency overrides before any action."""
    runner = load_runner()
    with patch.object(subprocess, "run") as run, pytest.raises(SystemExit) as error:
        runner.main(options.split())
    assert error.value.code == 2
    run.assert_not_called()


@pytest.mark.parametrize(
    ("variable", "value"), [("MOLECULE_OPTS", "override"), ("MOLECULE_GLOB", "override"), ("MOLECULE_GLOB", "")]
)
def test_reject_environment_overrides(variable, value, monkeypatch):
    """Do not silently ignore legacy options or change discovery outside recovery scope."""
    monkeypatch.setenv(variable, value)
    with patch.object(subprocess, "run") as run, pytest.raises(SystemExit) as error:
        load_runner().main([])
    assert error.value.code == 2
    run.assert_not_called()


@pytest.mark.parametrize("options", [[], ["--report"], ["--no-report", "--command-borders"], ["--no-command-borders"]])
def test_native_all_scenarios_and_output_options(options, monkeypatch):
    """Let native Molecule orchestrate all scenarios from the collection root with one worker."""
    monkeypatch.delenv("MOLECULE_OPTS", raising=False)
    monkeypatch.delenv("MOLECULE_GLOB", raising=False)
    with patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
        assert load_runner().main(options) == 0
    assert run.call_args.args[0] == [sys.executable, "-m", "molecule", "test", "--workers", "1", "--all", *options]
    assert run.call_args.kwargs["cwd"] == ROOT


def test_recovery_timeout_terminates_process_group(tmp_path, monkeypatch):
    """Kill and reap a benign Python recovery tree, never a container process."""
    runner = load_runner()
    child_pid = tmp_path / "child.pid"
    code = (
        "import subprocess,sys,time; from pathlib import Path; "
        "child=subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
        "Path(sys.argv[1]).write_text(str(child.pid)); time.sleep(60)"
    )
    command = [sys.executable, "-c", code, str(child_pid)]
    real_popen = subprocess.Popen
    processes = []

    def popen(*args, **kwargs):
        process = real_popen(*args, **kwargs)
        processes.append(process)
        return process

    started = time.monotonic()
    try:
        with monkeypatch.context() as scoped:
            scoped.setattr(subprocess, "Popen", popen)
            with pytest.raises(subprocess.TimeoutExpired):
                runner._run_recovery(command, ROOT, timeout=1)
        assert time.monotonic() - started < 5
        assert len(processes) == 1
        assert processes[0].returncode is not None
        assert child_pid.exists()
        ps = shutil.which("ps")
        assert ps is not None
        state = subprocess.run(  # noqa: S603
            [ps, "-o", "stat=", "-p", child_pid.read_text()],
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


@pytest.mark.parametrize("selection", [None, "fedora_minimal"])
def test_cli_discovery_without_actions(selection):
    """Discover scenarios through the executable entry point without starting containers."""
    command = [sys.executable, str(ROOT / "tests/run_molecule.py"), "--list"]
    if selection:
        command.extend(["-s", selection])
    result = subprocess.run(command, cwd=ROOT / "extensions", capture_output=True, text=True, check=False, timeout=30)  # noqa: S603
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.splitlines()[0].startswith("Runtime: python=")
    assert result.stdout.splitlines()[1:] == ([selection] if selection else ["default", "fedora_minimal"])


@pytest.mark.parametrize(
    ("versions", "rejected"),
    [
        ({"python": "3.14.4", "ansible-core": "2.22.0"}, "python 3.14.4"),
        ({"python": "3.15.2", "ansible-core": "2.21.0"}, "ansible-core 2.21.0"),
    ],
)
def test_reject_unsupported_runtime(versions, rejected, monkeypatch, capsys):
    """Apply the same runtime constraints before CLI execution as before pytest execution."""
    runner = load_runner()
    monkeypatch.setattr(runner, "runtime_versions", lambda: versions)
    with patch.object(subprocess, "run") as run, pytest.raises(SystemExit) as error:
        runner.main([])
    assert error.value.code == 2
    assert rejected in capsys.readouterr().err
    run.assert_not_called()


@pytest.mark.parametrize(("outcome", "expected"), [(KeyboardInterrupt(), 130), (-15, 143)])
def test_interrupt_and_signal_status(outcome, expected):
    """Retain interrupted status while still attempting failure recovery."""
    runner = load_runner()
    kwargs = (
        {"side_effect": outcome}
        if isinstance(outcome, BaseException)
        else {"return_value": SimpleNamespace(returncode=outcome)}
    )
    with patch.object(subprocess, "run", **kwargs), patch.object(runner, "recover") as recover:
        assert runner.main([]) == expected
    recover.assert_called_once_with(["default", "fedora_minimal"])


def test_recovery_covers_all_selected_scenarios():
    """Recover independently even if one scenario's cleanup fails."""
    runner = load_runner()
    with patch.object(runner, "_run_recovery", side_effect=[OSError("failure"), 0, 0, 0]) as recover:
        runner.recover(["default", "fedora_minimal"])
    assert [item.args[0][3:] for item in recover.call_args_list] == [
        [action, "-s", scenario] for scenario in ("default", "fedora_minimal") for action in ("cleanup", "destroy")
    ]
