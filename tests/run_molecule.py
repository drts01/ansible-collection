"""Run native Molecule orchestration with runtime checks and bounded failure recovery."""

import argparse
import os
import signal
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

from runtime import runtime_versions, validate_runtime

ROOT = Path(__file__).resolve().parents[1]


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


def recover(scenarios: list[str]) -> None:
    """Attempt both teardown actions for every selected scenario without masking failure."""
    for scenario in scenarios:
        for action in ("cleanup", "destroy"):
            try:
                code = _run_recovery([sys.executable, "-m", "molecule", action, "-s", scenario], ROOT)
                if code:
                    print(f"Fallback {action} for {scenario} failed with exit code {code}", file=sys.stderr, flush=True)
            except Exception as error:  # noqa: BLE001
                print(
                    f"Fallback {action} for {scenario} failed: {type(error).__name__}: {error}",
                    file=sys.stderr,
                    flush=True,
                )


def main(argv: list[str] | None = None) -> int:
    """Validate selection and runtime before invoking native, serial Molecule execution."""
    scenarios = sorted(path.parent.name for path in (ROOT / "extensions/molecule").rglob("molecule.yml"))
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "-s",
        "--scenario-name",
        choices=scenarios,
    )
    parser.add_argument("--list", action="store_true", help="List selected scenarios without running lifecycle actions")
    for option in ("report", "command-borders"):
        parser.add_argument(f"--{option}", action=argparse.BooleanOptionalAction, default=None)
    args = parser.parse_args(argv)
    if os.environ.get("MOLECULE_OPTS", "").strip():
        parser.error("Unset MOLECULE_OPTS; pass output options directly to this runner.")
    if "MOLECULE_GLOB" in os.environ:
        parser.error("Unset MOLECULE_GLOB; use the collection's extensions/molecule/ scenarios.")
    if not scenarios:
        parser.error("No Molecule scenarios found in extensions/molecule/.")
    if args.scenario_name:
        scenarios = [args.scenario_name]
    versions = runtime_versions()
    try:
        validate_runtime(ROOT, versions)
    except ValueError as error:
        parser.error(str(error))
    print("Runtime: " + ", ".join(f"{name}={value}" for name, value in versions.items()), flush=True)
    if args.list:
        print("\n".join(scenarios), flush=True)
        return 0
    command = [sys.executable, "-m", "molecule", "test", "--workers", "1"]
    command.extend(["-s", args.scenario_name] if args.scenario_name else ["--all"])
    for option in ("report", "command-borders"):
        value = getattr(args, option.replace("-", "_"))
        if value is not None:
            command.append(f"--{'' if value else 'no-'}{option}")
    try:
        result = subprocess.run(command, cwd=ROOT, check=False, shell=False)  # noqa: S603
        code = result.returncode if result.returncode >= 0 else 128 - result.returncode
    except OSError as error:
        print(f"Molecule launch failed: {error}", file=sys.stderr, flush=True)
        code = 1
    except KeyboardInterrupt:
        print("Molecule interrupted", file=sys.stderr, flush=True)
        code = 130
    if code:
        recover(scenarios)
    return code


if __name__ == "__main__":
    sys.exit(main())
