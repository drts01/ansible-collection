---
description: 'Python plugin, helper, and test conventions for the Ansible collection'
applyTo: '**/*.py'
---

# Python instructions

Read [AGENTS.md](../../AGENTS.md) for validation commands and runtime/configuration sources.
Distinguish the project tooling interpreter from Ansible-managed target interpreters;
check the supported target runtime before using newer syntax in code executed on managed hosts.

## Implement focused changes

- Follow existing collection plugin interfaces and keep standalone test tooling separate from shipped plugins.
- Prefer the standard library and existing declared dependencies;
  add a framework only when the requested behavior needs it.
- Use modern built-in type annotations, descriptive names, and docstrings consistent with the configured Ruff rules.
  Let per-file lint configuration govern test-signature and documentation exceptions.
- Invoke subprocesses with argument lists and explicit working directories;
  keep user input out of shell command strings.
- Bound diagnostic and recovery subprocesses, terminate their process groups, and preserve the primary failure status.
- Keep runtime checks shared between pytest and the Molecule CLI entry point.
  Record effective interpreter and dependency versions rather than inferring compatibility from environment names.

## Test changed behavior

Add focused pytest regressions under `tests/unit/` for affected success, failure, and boundary cases.
Mock lifecycle subprocesses for orchestration tests; keep discovery checks free of container lifecycle actions.
Preserve the real benign process-tree timeout regression when changing recovery handling.
Run Molecule through `tests/run_molecule.py`; keep scenario execution out of pytest fixtures.
Follow [TESTING.md](../../TESTING.md) for coverage, artifacts, and container/VM validation limits.
