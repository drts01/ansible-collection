"""Regressions for authoritative CI routing and aggregate results."""

import json
import os
from pathlib import Path
from unittest.mock import patch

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


def test_ci_routes_tests_without_duplicate_reports() -> None:
    """Keep one automatic workflow and make test execution authoritative."""
    workflow = (ROOT / ".github/workflows/tests.yml").read_text()
    molecule = (ROOT / ".github/workflows/molecule.yml").read_text()
    assert "branches: [trunk]" in workflow
    assert "  pull_request:" in workflow
    assert "    uses: ./.github/workflows/molecule.yml" in workflow
    assert "  workflow_call:" in molecule
    assert "  push:" not in molecule and "  pull_request:" not in molecule
    assert "  build-import:" not in molecule
    assert "uv run --frozen pytest tests/unit/" in workflow
    assert "uv run --frozen pytest tests/integration/" in molecule
    assert "python-version: '3.14'" in workflow
    assert "unit-galaxy" not in workflow and "unit-source" not in workflow
    for text in (workflow, molecule):
        assert "uv sync --frozen --group dev" in text
        assert "continue-on-error" not in text
        assert "--cov-report=" not in text
        assert "tests/molecule/" not in text
