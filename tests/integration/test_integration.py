"""Run discovered Molecule scenarios with failure-only teardown recovery."""

import os
import shlex
import signal
import subprocess
import sys
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pytest_ansible.molecule import MoleculeScenario


def _run_recovery(command: list[str], cwd: Path, timeout: float = 120) -> int:
    """Bound a recovery action and terminate its POSIX process group before returning."""
    process = subprocess.Popen(  # noqa: S603
        args=command,
        cwd=cwd,
        shell=False,
        text=True,
        start_new_session=True,
    )
    try:
        return process.wait(timeout=timeout)
    finally:
        # Kill descendants too, including any surviving an exited group leader.
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()


def test_integration(molecule_scenario: MoleculeScenario, request: pytest.FixtureRequest) -> None:
    """Keep Molecule's configured lifecycle and recover teardown after failure."""
    workers = getattr(request.config, "workerinput", {}).get(
        "workercount", getattr(request.config.option, "numprocesses", None)
    )
    if workers not in (None, 0, 1):
        message = "Molecule integration must run serially; use no xdist workers or -n 1."
        raise pytest.UsageError(message)

    message = (
        "MOLECULE_OPTS permits only --report, --no-report, --command-borders, and --no-command-borders; "
        "select scenarios through pytest and keep lifecycle execution serial."
    )
    try:
        options = shlex.split(os.environ.get("MOLECULE_OPTS", ""))
    except ValueError as error:
        raise pytest.UsageError(message) from error
    if any(
        option not in {"--report", "--no-report", "--command-borders", "--no-command-borders"} for option in options
    ):
        raise pytest.UsageError(message)

    molecule_scenario.parent_directory = Path(__file__).resolve().parents[2]
    try:
        proc = molecule_scenario.test()
        assert proc.returncode == 0, f"Molecule test {molecule_scenario.name} failed with exit code {proc.returncode}"
    except Exception as primary:
        # Molecule may abort its failure handler at cleanup, before reaching destroy.
        def recover(action: str, failure: Exception) -> None:
            try:
                returncode = _run_recovery(
                    [sys.executable, "-m", "molecule", action, "-s", molecule_scenario.name],
                    molecule_scenario.parent_directory,
                )
                if returncode:
                    failure.add_note(f"Fallback {action} failed with exit code {returncode}")
            except Exception as error:  # noqa: BLE001
                failure.add_note(f"Fallback {action} failed: {type(error).__name__}")

        try:
            recover("cleanup", primary)
        finally:
            recover("destroy", primary)
        raise
