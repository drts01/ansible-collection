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
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, call, patch

import pytest
from pytest_ansible.molecule import MoleculeScenario

ROOT = Path(__file__).resolve().parents[2]


def test_molecule_runs_from_collection_root() -> None:
    """Pass collection-root cwd regardless of pytest-ansible's discovered parent."""
    spec = importlib.util.spec_from_file_location("integration_runner", ROOT / "tests/integration/test_integration.py")
    module = importlib.util.module_from_spec(spec)
    molecule = ModuleType("pytest_ansible.molecule")
    molecule.MoleculeScenario = object
    with patch.dict(sys.modules, {"pytest_ansible.molecule": molecule}):
        spec.loader.exec_module(module)
    for name in ("default", "fedora_minimal"):
        for parent in (ROOT, ROOT / "extensions", ROOT / "extensions/molecule"):
            scenario = SimpleNamespace(name=name, parent_directory=parent)

            def run_scenario(scenario=scenario):
                assert scenario.parent_directory == ROOT
                assert (scenario.parent_directory / "galaxy.yml").is_file()
                assert (scenario.parent_directory / "extensions/molecule" / scenario.name / "molecule.yml").is_file()
                return SimpleNamespace(returncode=0)

            scenario.test = run_scenario
            module.test_integration(
                scenario, SimpleNamespace(config=SimpleNamespace(option=SimpleNamespace(numprocesses=0)))
            )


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
    spec = importlib.util.spec_from_file_location("integration_runner", ROOT / "tests/integration/test_integration.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("primary", "cleanup", "destroy"),
    list(product((0, 7, "error"), (0, 7, "error", "timeout"), (0, 7, "error", "timeout"))),
)
def test_failure_fallback_preserves_primary(primary, cleanup, destroy, monkeypatch):  # noqa: PLR0915
    """Attempt destroy after every cleanup outcome without replacing the primary error."""
    runner = load_runner()
    scenario = MoleculeScenario("fedora_minimal", ROOT / "extensions", "selected")
    calls = []
    primary_error = OSError("primary launch failure")
    processes = []
    kill_group = Mock()

    def run(*args, **kwargs):
        command = kwargs.get("args", args[0] if args else None)
        action = command[3]
        calls.append(action)
        assert command[:3] == [sys.executable, "-m", "molecule"]
        assert command[4:] == ["-s", "fedora_minimal"]
        assert kwargs["cwd"] == ROOT
        assert kwargs["check"] is False
        assert kwargs["shell"] is False
        assert kwargs["capture_output"] is False
        assert action == "test"
        if primary == "error":
            raise primary_error
        return subprocess.CompletedProcess(command, primary)

    def popen(*args, **kwargs):
        command = kwargs.get("args", args[0] if args else None)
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
    monkeypatch.setattr(subprocess, "run", run)
    request = SimpleNamespace(config=SimpleNamespace(option=SimpleNamespace(numprocesses=0)))
    if primary == 0:
        runner.test_integration(scenario, request)
        assert calls == ["test"]
    else:
        with pytest.raises((AssertionError, OSError)) as exc:
            runner.test_integration(scenario, request)
        assert calls == ["test", "cleanup", "destroy"]
        assert kill_group.call_args_list == [call(process.pid, signal.SIGKILL) for process in processes]
        for process in processes:
            assert process.wait.call_args_list == [call(timeout=120), call()]
        if primary == "error":
            assert exc.value is primary_error
        else:
            assert "7" in str(exc.value)
        notes = " ".join(getattr(exc.value, "__notes__", []))
        for action, outcome in (("cleanup", cleanup), ("destroy", destroy)):
            if outcome != 0:
                assert action in notes
            if outcome == "timeout":
                assert "TimeoutExpired" in notes


@pytest.mark.parametrize(
    "options",
    [
        "--all --workers 2",
        "--all",
        "--scenario-name default",
        "--scenario-name=default",
        "-s default",
        "-sdefault",
        "--workers 2",
        "--workers=2",
        "--parallel",
        "--no-parallel",
        "--shared-state",
        "--destroy never",
        "--",
        "--report --all",
        "'unterminated",
    ],
)
def test_reject_unsafe_molecule_options(options, monkeypatch):
    """Reject isolation and lifecycle overrides before invoking any Molecule command."""
    runner = load_runner()
    scenario = MoleculeScenario("default", ROOT, "selected")
    request = SimpleNamespace(config=SimpleNamespace(option=SimpleNamespace(numprocesses=0)))
    monkeypatch.setenv("MOLECULE_OPTS", options)
    with (
        patch.object(scenario, "test", return_value=SimpleNamespace(returncode=0)) as run,
        patch.object(subprocess, "Popen") as popen,
        pytest.raises(pytest.UsageError, match="MOLECULE_OPTS"),
    ):
        runner.test_integration(scenario, request)
    run.assert_not_called()
    popen.assert_not_called()


@pytest.mark.parametrize("options", ["", "   ", "--report", "--no-report --command-borders", "'--no-command-borders'"])
def test_allow_output_only_molecule_options(options, monkeypatch):
    """Keep empty defaults and shlex-quoted output-only controls compatible."""
    runner = load_runner()
    scenario = MoleculeScenario("default", ROOT, "selected")
    request = SimpleNamespace(config=SimpleNamespace(option=SimpleNamespace(numprocesses=0)))
    monkeypatch.setenv("MOLECULE_OPTS", options)
    with patch.object(scenario, "test", return_value=SimpleNamespace(returncode=0)) as run:
        runner.test_integration(scenario, request)
    run.assert_called_once_with()
    assert os.environ["MOLECULE_OPTS"] == options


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


@pytest.mark.parametrize("workers", [2, "auto", "logical", 4])
def test_reject_parallel_integration(workers):
    """Reject shared-resource concurrency before any Molecule action."""
    runner = load_runner()
    scenario = MoleculeScenario("default", ROOT, "selected")
    request = SimpleNamespace(config=SimpleNamespace(option=SimpleNamespace(numprocesses=workers)))
    with (
        patch.object(scenario, "test", return_value=SimpleNamespace(returncode=0)) as run,
        pytest.raises(pytest.UsageError, match="serial"),
    ):
        runner.test_integration(scenario, request)
    run.assert_not_called()


def test_reject_parallel_on_xdist_worker():
    """Use workerinput because xdist clears numprocesses on remote workers."""
    runner = load_runner()
    scenario = MoleculeScenario("default", ROOT, "selected")
    config = SimpleNamespace(option=SimpleNamespace(numprocesses=None), workerinput={"workercount": 2})
    with (
        patch.object(scenario, "test", return_value=SimpleNamespace(returncode=0)) as run,
        pytest.raises(pytest.UsageError, match="serial"),
    ):
        runner.test_integration(scenario, SimpleNamespace(config=config))
    run.assert_not_called()


@pytest.mark.parametrize("workers", [None, 0, 1])
def test_allow_serial_integration(workers):
    """Accept disabled xdist or a single worker."""
    runner = load_runner()
    scenario = MoleculeScenario("default", ROOT, "selected")
    request = SimpleNamespace(config=SimpleNamespace(option=SimpleNamespace(numprocesses=workers)))
    with patch.object(scenario, "test", return_value=SimpleNamespace(returncode=0)) as run:
        runner.test_integration(scenario, request)
    run.assert_called_once_with()


@pytest.mark.parametrize(
    ("selection", "expected"), [(None, {"default", "fedora_minimal"}), ("fedora_minimal", {"fedora_minimal"})]
)
def test_plugin_collection_and_selection(selection, expected):
    """Use actual pytest-ansible discovery and pytest selection without running scenarios."""
    command = [
        sys.executable,
        "-m",
        "pytest",
        "--collect-only",
        "-q",
        "--no-cov",
        "-o",
        "addopts=",
        "tests/integration/test_integration.py",
    ]
    if selection:
        command.extend(["-k", selection])
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False, timeout=60)  # noqa: S603
    assert result.returncode == 0, result.stdout + result.stderr
    nodeids = [line for line in result.stdout.splitlines() if "::test_integration[" in line]
    assert len(nodeids) == len(expected)
    assert {line.rsplit("-", 1)[-1].rstrip("]") for line in nodeids} == expected
