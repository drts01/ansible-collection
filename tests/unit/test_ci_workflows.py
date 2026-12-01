"""Regressions for authoritative CI routing and aggregate results."""

import json
import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_ci_gate_requires_every_check() -> None:
    """Reject failed, cancelled, or skipped checks, except non-PR changelogs."""
    workflow = (ROOT / ".github/workflows/tests.yml").read_text()
    gate = workflow.split("  all_green:\n", 1)[1]
    script = gate.split("python - <<'PY'\n", 1)[1].split("\n          PY", 1)[0]
    script = "\n".join(line[10:] for line in script.splitlines())
    checks = {
        name: {"result": "success"}
        for name in (
            "changelog",
            "build-import",
            "ansible-lint",
            "sanity",
            "coverage",
            "molecule",
        )
    }
    dependencies = gate.split("    needs:\n", 1)[1].split("    runs-on:", 1)[0]
    assert {line.strip().removeprefix("- ") for line in dependencies.splitlines() if line.strip()} == set(checks)
    for event in ("push", "pull_request", "workflow_dispatch"):
        for name in checks:
            for result in ("success", "failure", "cancelled", "skipped"):
                results = {key: dict(value) for key, value in checks.items()}
                results[name]["result"] = result
                allowed = result == "success" or (
                    name == "changelog" and result == "skipped" and event != "pull_request"
                )
                with patch.dict(os.environ, NEEDS_JSON=json.dumps(results), EVENT_NAME=event):
                    try:
                        exec(compile(script, "all_green", "exec"), {})  # noqa: S102 - Test only the checked-in gate.
                    except AssertionError:
                        assert not allowed, (event, name, result)
                    else:
                        assert allowed, (event, name, result)


def test_sanity_uses_one_locked_runtime_without_generated_matrix() -> None:
    """Keep sanity on the supported runtime instead of upstream matrix defaults."""
    workflow = yaml.safe_load((ROOT / ".github/workflows/tests.yml").read_text())
    sanity = workflow["jobs"]["sanity"]
    assert "uses" not in sanity
    assert "strategy" not in sanity
    collection = "ansible_collections/drts/casc"
    assert sanity["defaults"]["run"]["working-directory"] == collection
    steps = sanity["steps"]
    checkout = next(step for step in steps if step.get("uses", "").startswith("actions/checkout@"))
    assert checkout["with"]["path"] == collection
    assert any(
        step.get("run") == "uv run --frozen ansible-test sanity --docker default --python 3.15 --requirements -v"
        for step in steps
    )
    upload = next(step for step in steps if step.get("uses", "").startswith("actions/upload-artifact@"))
    assert upload["if"] == "always()"
    assert upload["with"]["path"] == f"{collection}/tests/output/"


def test_ci_routes_tests_without_duplicate_reports() -> None:
    """Keep one automatic workflow and make test execution authoritative."""
    workflow = (ROOT / ".github/workflows/tests.yml").read_text()
    molecule = (ROOT / ".github/workflows/molecule.yml").read_text()
    assert "branches: [trunk]" in workflow
    assert "  pull_request:" in workflow
    assert "    uses: $/.github/workflows/molecule.yml" in workflow
    assert "  workflow_call:" in molecule
    assert "  push:" not in molecule
    assert "  pull_request:" not in molecule
    assert "  build-import:" not in molecule
    assert "uv run --frozen pytest tests/unit/" in workflow
    assert "uv run --frozen python tests/run_molecule.py" in molecule
    assert "pytest" not in molecule
    assert "python-version: '3.15'" in workflow
    assert "unit-galaxy" not in workflow
    assert "unit-source" not in workflow
    for text in (workflow, molecule):
        assert "uv sync --locked --group dev" in text
        assert "uv sync --frozen" not in text
        assert "continue-on-error" not in text
        assert "--cov-report=" not in text
        assert "tests/molecule/" not in text


@pytest.mark.parametrize(
    ("filename", "job_name", "command"),
    [
        ("tests.yml", "coverage", "uv run --frozen pytest tests/unit/"),
        ("tests.yml", "sanity", "uv run --frozen ansible-test sanity"),
        ("molecule.yml", "molecule", "uv run --frozen python tests/run_molecule.py"),
    ],
)
def test_test_jobs_validate_lock_before_frozen_execution(filename, job_name, command) -> None:
    """Reject stale locks before running tests without re-resolution."""
    workflow = yaml.safe_load((ROOT / ".github/workflows" / filename).read_text())
    commands = [step["run"] for step in workflow["jobs"][job_name]["steps"] if "run" in step]
    sync_index = commands.index("uv sync --locked --group dev")
    execution_index = next(index for index, script in enumerate(commands) if command in script)
    assert sync_index < execution_index
    assert all("uv sync --frozen" not in command for command in commands)


@pytest.mark.parametrize("filename", ["tests.yml", "molecule.yml", "ci.yaml"])
def test_concurrency_cancels_only_superseded_pull_requests(filename) -> None:
    """Give non-PR runs independent groups, including successive default-branch pushes."""
    workflow = yaml.safe_load((ROOT / ".github/workflows" / filename).read_text())
    concurrency = workflow["concurrency"]
    prefix = "molecule-" if filename == "molecule.yml" else ""
    assert concurrency["group"] == (
        prefix + "${{ github.workflow }}-${{ github.event.pull_request.number || github.run_id }}"
    )
    assert concurrency["cancel-in-progress"] == "${{ github.event_name == 'pull_request' }}"


@pytest.mark.parametrize("filename", ["tests.yml", "molecule.yml", "ci.yaml"])
def test_owned_jobs_have_timeouts_and_unpersisted_checkout(filename) -> None:
    """Bound owned jobs without trying to configure upstream reusable job internals."""
    workflow = yaml.safe_load((ROOT / ".github/workflows" / filename).read_text())
    for job in workflow["jobs"].values():
        if "uses" in job:
            continue
        assert 0 < job["timeout-minutes"] <= 30
        for step in job["steps"]:
            if step.get("uses", "").startswith("actions/checkout@"):
                assert step["with"]["persist-credentials"] is False


def test_releases_queue_without_cancelling_publishing() -> None:
    """Serialize publishing across tags without replacing pending releases."""
    workflow = yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text())
    assert workflow["concurrency"] == {
        "group": "release-galaxy-caller",
        "cancel-in-progress": False,
        "queue": "max",
    }
    assert workflow["permissions"] == {"contents": "read"}


def test_validation_permissions_match_upstream_contract() -> None:
    """Keep default access read-only and constrain every reusable caller explicitly."""
    workflow = yaml.safe_load((ROOT / ".github/workflows/tests.yml").read_text())
    assert workflow["permissions"] == {"contents": "read"}
    expected = {
        "changelog": {"contents": "read"},
        "build-import": {"contents": "read"},
        "ansible-lint": {"contents": "read"},
        "sanity": {"contents": "read"},
        "molecule": {"contents": "read"},
        "coverage": {"contents": "read"},
        "all_green": {},
    }
    assert {name: job.get("permissions") for name, job in workflow["jobs"].items()} == expected


def test_artifact_only_jobs_have_read_only_permissions() -> None:
    """Do not inherit content or PR write access from reusable-workflow callers."""
    tests = yaml.safe_load((ROOT / ".github/workflows/tests.yml").read_text())
    molecule = yaml.safe_load((ROOT / ".github/workflows/molecule.yml").read_text())
    assert tests["jobs"]["coverage"]["permissions"] == {"contents": "read"}
    assert tests["jobs"]["molecule"]["permissions"] == {"contents": "read"}
    assert tests["jobs"]["all_green"]["permissions"] == {}
    assert molecule["permissions"] == {"contents": "read"}


@pytest.mark.parametrize("exit_code", [0, 7])
def test_molecule_retains_transcript_without_junit(tmp_path, monkeypatch, exit_code) -> None:
    """Retain runtime evidence, both output streams, and native runner status without JUnit."""
    workflow = yaml.safe_load((ROOT / ".github/workflows/molecule.yml").read_text())
    steps = workflow["jobs"]["molecule"]["steps"]
    execution = next(step for step in steps if "uv run --frozen python" in step.get("run", ""))
    assert execution["shell"] == "bash"
    assert "uv run --frozen python tests/run_molecule.py 2>&1" in execution["run"]
    assert "set -o pipefail" in execution["run"]
    uv = tmp_path / "uv"
    uv.write_text(
        "#!/bin/sh\n"
        '[ "$*" = "run --frozen python tests/run_molecule.py" ] || exit 99\n'
        "printf 'Runtime: python, executable, ansible-core\\n'\n"
        "printf 'phase failure\\n' >&2\n"
        f"exit {exit_code}\n"
    )
    uv.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    result = subprocess.run(  # noqa: S603 - Execute only the checked-in workflow with a local uv stub.
        ["/bin/bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", execution["run"]],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == exit_code, result.stderr
    transcript = tmp_path / "tests/output/molecule/molecule.log"
    assert transcript.read_text() == "Runtime: python, executable, ansible-core\nphase failure\n"
    assert transcript.read_text() == result.stdout
    assert not (tmp_path / "tests/output/junit/results.xml").exists()
    upload = next(step for step in steps if step.get("uses", "").startswith("actions/upload-artifact@"))
    assert steps.index(upload) > steps.index(execution)
    assert upload["if"] == "always()"
    assert upload["with"]["name"] == "molecule-logs-and-diagnostics"
    assert upload["with"]["path"] == "tests/output/molecule/"
