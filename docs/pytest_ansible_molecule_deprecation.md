# Replace pytest-ansible with native Molecule

Research and implementation date: 2026-11-29.

## Record the upstream guidance

The tagged pytest-ansible 26.11.0 README deprecates the entire project and states planned end-of-life in December 2026.
Its Molecule integration is on a faster removal track, with no exact removal version or date stated.
Keep pytest for unit tests; use native Molecule for scenario orchestration.
Use tox-ansible's Molecule test type when introducing a collection compatibility matrix. [1]

The deprecated wrapper starts a separate Molecule process for each pytest scenario.
That model cannot coordinate native Molecule shared state or worker orchestration. [1],
[2] Do not replace it with another pytest fixture that recreates the same limitation.

## Use the implemented replacement

- Install explicit Molecule, pytest, Podman plugins, and pytest-cov with `uv sync --locked --group dev`.
- Run `uv run --frozen python tests/run_molecule.py` for native, one-worker multi-scenario execution.
- Select one scenario with `-s fedora_minimal`; list selected scenario files without lifecycle actions with `--list`.
- Pass `--report`, `--no-report`, `--command-borders`, or `--no-command-borders` directly.
- Unset nonempty `MOLECULE_OPTS` and any `MOLECULE_GLOB` definition;
  reject overrides rather than silently changing scope.
- Run the same entry point through `tox run -e molecule`, forwarding options after `--`.

Run native Molecule from the collection root beside `galaxy.yml`.
Locked Molecule 26.11.1 discovers `extensions/molecule/**/molecule.yml` there
and locates the shared collection configuration; no scenario relocation is required. [3],
[4] The runner lists those files to validate selection and establish fallback teardown scope.
Tests exercise native discovery and shared configuration loading separately from lifecycle actions.

Keep the custom tox environment rather than introducing a generated matrix during this migration.
Generated environment names alone do not establish compatibility
when the lock-based runner selects project dependencies.
Verify effective runtime versions before claiming additional matrix coverage. [5]

## Preserve safeguards and record behavior changes

Share Python and ansible-core constraint validation between pytest
and the CLI runner through [`tests/runtime.py`](../tests/runtime.py).
Print effective runtime versions and interpreter path before running scenarios.
Keep pytest's unit-session header, JUnit runtime properties, and coverage unchanged.

Preserve independently bounded failure-only cleanup and destroy attempts, including process-group termination.
Native Molecule's failure handler calls cleanup before destroy without a `finally` between them;
a cleanup exception can otherwise prevent destruction. [6] Allow 120 seconds per fallback action
and log recovery failures without replacing the original status.
For an all-scenario failure, attempt both actions for every selected scenario, even scenarios not yet executed.

Use native serial execution's fail-fast behavior: the first failed scenario stops the multi-scenario test command.
This differs from pytest's former independent scenario tests.
Run scenarios individually to investigate each failure rather than adding a second multi-scenario orchestrator.

Retain integration logs, diagnostics, and exit status instead of integration JUnit.
Molecule's `--report` writes terminal summaries and details,
not pytest-compatible XML. [7] CI captures stdout and stderr, including runtime evidence,
in `tests/output/molecule/molecule.log`, preserves failure with `pipefail`,
and always attempts to upload the `molecule-logs-and-diagnostics` artifact.
Keep unit-test JUnit and coverage separate.

Read [`TESTING.md`](../TESTING.md) for commands and current validation limits.
Do not treat the historical wrapper-backed `chronyd` failure as validation of the replacement runner.
Container-backed lifecycle validation remains separate from unit tests and action-free discovery checks.

## Primary sources

- [1]
  [pytest-ansible 26.11.0 deprecation and migration guidance](https://github.com/ansible/pytest-ansible/blob/v26.11.0/README.md).
- [2]
  [pytest-ansible 26.11.0 Molecule wrapper](https://github.com/ansible/pytest-ansible/blob/v26.11.0/src/pytest_ansible/molecule.py).
- [3]
  [Molecule 26.11.1 collection detection and configuration lookup](https://github.com/ansible/molecule/blob/v26.11.1/src/molecule/util.py).
- [4]
  [Molecule 26.11.1 discovery constants](https://github.com/ansible/molecule/blob/v26.11.1/src/molecule/constants.py).
- [5]
  [tox-ansible 26.11.1 Molecule configuration](https://github.com/ansible/tox-ansible/blob/v26.11.1/docs/configuration.md).
- [6]
  [Molecule 26.11.1 scenario orchestration and recovery](https://github.com/ansible/molecule/blob/v26.11.1/src/molecule/command/base.py).
- [7]
  [Molecule 26.11.1 terminal reporting](https://github.com/ansible/molecule/blob/v26.11.1/src/molecule/reporting/rendering.py).
