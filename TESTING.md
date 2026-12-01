# Testing Guide

This document provides comprehensive information on testing the `drts.casc` Ansible collection.

Use this guide for testing behavior, commands, troubleshooting, and known validation limits.
Use project configuration for exact tool and dependency settings.

## Table of Contents

- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Running Tests with Coverage](#running-tests-with-coverage)
- [Tox Environments](#tox-environments)
- [Runtime Compatibility](#runtime-compatibility)
- [Molecule Testing](#molecule-testing)
- [Coverage Reports](#coverage-reports)
- [CI/CD Testing](#cicd-testing)
- [Test Directory Structure](#test-directory-structure)
- [Writing Tests](#writing-tests)
- [Troubleshooting](#troubleshooting)

## Prerequisites

- **Python 3.15+**: Required for running tests (`.python-version` selects 3.15)
- **uv**: Fast Python package installer and resolver
- **Podman**: Container runtime for Molecule tests
- **Git**: Version control

### Installing Prerequisites

```bash
# Install uv (if not already installed)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install Podman (macOS)
brew install podman

# Install Podman (Fedora/RHEL)
sudo dnf install podman
```

## Installation

Clone the repository and install dependencies:

```bash
git clone https://github.com/drts01/ansible-collection.git
cd ansible-collection

# Install all development dependencies
uv sync --locked --group dev

# Include tox and lint tools for the commands below
uv sync --locked --group dev --group lint --group build

# Expose the installed tools, including tox, in this shell
. .venv/bin/activate
```

## Quick Start

Run unit tests with coverage without starting containers:

```bash
# Using uv directly
uv run pytest tests/unit/

# Using tox
tox run -e coverage

# Run only unit tests
uv run pytest tests/unit/ -v

# Run all Molecule scenarios serially (requires Podman)
uv run --frozen python tests/run_molecule.py
```

### Quick Reference: When to Use Each Command

| Command               | Use Case                                 | When to Run                     |
| --------------------- | ---------------------------------------- | ------------------------------- |
| `tox run -e sanity`   | Quick validation of code standards       | Before committing changes       |
| `tox run -e lint`     | Ansible-lint checks                      | After modifying playbooks/roles |
| `tox run -e coverage` | Source-checkout unit tests with coverage | Before pushing to remote        |
| `tox run -e molecule` | Integration tests with containers        | After role/playbook changes     |
| `tox list`            | See all available environments           | When exploring test options     |

## Running Tests with Coverage

Run pytest from the repository root to generate reports at the configured paths.
The pytest option `--cov=plugins` and the coverage source configuration both target the plugin source tree without
requiring collection installation.
Do not add bare `--cov-report=html` or `--cov-report=xml` flags: use the configured paths.

### Local Testing

```bash
# Run unit tests with configured HTML, XML, and terminal coverage reports
uv run pytest tests/unit/

# View HTML coverage report
open tests/output/coverage/html/index.html  # macOS
xdg-open tests/output/coverage/html/index.html  # Linux
```

### Coverage Report Formats

- **HTML**: `tests/output/coverage/html/index.html` - Interactive browsable report
- **XML**: `tests/output/coverage/coverage.xml` - For CI/CD integration
- **Terminal**: Immediate feedback with missing lines highlighted
- **JUnit**: `tests/output/junit/results.xml` - Test execution results

## Tox Environments

This project uses [tox](https://tox.wiki/) with [tox-ansible](https://ansible.readthedocs.io/projects/tox-ansible/)
and [tox-uv](https://github.com/tox-dev/tox-uv) for test automation.

### Available Environments

List all available environments:

```bash
tox list
```

### Coverage Environment

Run source-checkout unit tests with coverage reporting (no containers):

```bash
tox run -e coverage
```

This generates:

- HTML coverage report
- XML coverage report
- Terminal output with missing lines
- JUnit XML for test results

### Lint Environment

Run Ansible linting (yamllint runs via pre-commit hooks):

```bash
tox run -e lint
```

### Sanity Environment

Run ansible-test sanity checks locally for quick validation:

```bash
tox run -e sanity
```

**What it checks:**

- **Import validation**: Python import errors in plugins/modules
- **Syntax**: YAML, Python, and Jinja2 syntax errors
- **Documentation**: Ansible module/plugin documentation format
- **Best practices**: Ansible coding standards and conventions
- **Metadata**: galaxy.yml and runtime.yml validation
- **Code quality**: Basic pylint/pydocstyle checks

**Note**: This runs with `--local` flag for fast execution without Docker.
CI runs containerized sanity tests for consistency.
Most checks will be identical, but there may be minor environment differences.

**To match CI exactly** (requires Docker/Podman):

```bash
uv run --frozen ansible-test sanity --docker default --python 3.15 --requirements -v
```

### Molecule Environment

Run Molecule scenarios through the native CLI runner:

```bash
tox run -e molecule

# Run only the fedora_minimal scenario
tox run -e molecule -- -s fedora_minimal
```

The molecule environment runs `python {tox_root}/tests/run_molecule.py` and forwards arguments after `--`.
The runner lists scenario files under `extensions/molecule/` and executes native Molecule from the collection root,
preserving the shared `extensions/molecule/config.yml`.
Run scenarios serially; the runner does not offer parallel workers.
Pass `--report`, `--no-report`, `--command-borders`, or `--no-command-borders` directly to the runner.
Unset `MOLECULE_OPTS`: any nonempty value is rejected rather than silently changing its former wrapper semantics.
Unset `MOLECULE_GLOB`, including empty values, to keep native discovery aligned with fallback teardown scope.
Native serial multi-scenario execution stops at the first failure, unlike pytest's former independent tests;
run scenarios individually when investigating failures in each.
Use `-s <scenario>` instead of pytest `-k`, and `--list` instead of pytest `--collect-only`.

On scenario failure, the runner attempts fallback cleanup and destruction independently,
with a 120-second timeout per action.
Recovery failures are logged without replacing the original exit status.
For an all-scenario failure, attempt both recovery actions for every selected scenario, including those not yet run.
Shared lifecycle tasks collect container logs and selected state fields before destruction;
diagnostics use a 20-second deadline per command and retain the final 64 KiB of each output.
Inspect `tests/output/molecule/<scenario>/` for snapshots.
Diagnostic collection is best effort and does not prevent destruction.

## Runtime Compatibility

Use Python 3.15 or newer for the locked tooling with ansible-core 2.22.0.
Python 3.14 is no longer supported by the development tooling.

Python 3.15 migration validation (2026-11-29, macOS):

- Regenerate `uv.lock` with `/opt/homebrew/bin/python3.15` (3.15.2); locked package versions remain unchanged.
- Install successfully with `uv sync --locked --group dev --group build --python /opt/homebrew/bin/python3.15`.
- Pass all 160 unit tests with `uv run --frozen pytest tests/unit/`
  and `uv run --frozen --group build tox run -e coverage`, both on Python 3.15.2 and ansible-core 2.22.0.
- Report 100% plugin coverage across 16 statements; generate HTML, XML, and JUnit reports.
- Discover `default` and `fedora_minimal` without lifecycle actions using
  `uv run --frozen python tests/run_molecule.py --list` and
  `uv run --frozen --group build tox run -e molecule -- --list`.
- Confirm `tox --ansible list` generates no Python 3.14 environments;
  generated environments do not establish compatibility.
- Pass Ruff lint and formatting for the three updated test files.
  The configured hook split two existing composite assertions while formatting changed files.

Do not treat these checks as container lifecycle or hosted CI validation; neither was run for the Python 3.15 migration.

Historical native-runner migration validation on Python 3.14.4 passed 159 unit tests, including failure-recovery tests,
both directly and through locked tox coverage.
Direct and tox `--list` checks discovered both scenarios without lifecycle actions.
Historical validation before the native-runner migration passed unit tests locally on Python 3.14.4 with
that Ansible version.
A selected `fedora_minimal` integration run with the former pytest wrapper failed during convergence
because `chronyd` could not start; failure status, diagnostic capture, and container removal were verified at that time.
This is not evidence that the collection roles pass integration tests or
that the full declared Ansible support range has been tested.

Native-runner follow-up validation (2026-11-30, macOS with Podman VM, Python 3.15.2 and ansible-core 2.22.0):

- Install locked dependencies with `uv sync --locked --group dev --group build`.
- Reproduce the `chronyd` failure with exit `2`; retain diagnostics and remove the disposable containers.
- Restore Fedora's `!` ExecStart prefix in the container fixture to avoid systemd credential setup failure.
  Keep `-x` to disable clock control; do not grant extra capabilities or modify the production service.
- Install mandatory `procps-ng` for the role's `sysctl` dependency, including persistence-only configuration.
- Pass `uv run --frozen python tests/run_molecule.py -s fedora_minimal` with exit `0` in 384.35 seconds,
  including converge, idempotence, verify, cleanup, and destroy.
- Pass `uv run --frozen python tests/run_molecule.py -s default` with exit `0` in 63.24 seconds, including converge,
  idempotence, verify, cleanup, and destroy.
  Validate the scenarios independently; do not treat these runs as a single all-scenario invocation.
- Confirm both disposable containers are absent after validation.
- Pass all 161 unit tests with `uv run --frozen pytest tests/unit/`; report 100% plugin coverage.
- Retain the default transcript in `tests/output/default-native.log`
  and diagnostics in `tests/output/molecule/default/`.
- Retain transcripts in `tests/output/fedora_minimal-*.log` and diagnostics in `tests/output/molecule/fedora_minimal/`.

Do not extend this result to hosted CI, time synchronization, fresh SSH/SFTP access, or live kernel sysctl enforcement;
those paths remain unvalidated.

Pytest checks its effective interpreter and installed ansible-core against `pyproject.toml` before running tests.
The unit session header and JUnit suite properties record the actual Python version, interpreter path,
and Ansible version.
The Molecule runner independently validates the same runtime constraints and prints that evidence before execution.
A mismatched runtime fails before test or scenario execution;
refresh the environment with the locked installation command rather than bypassing the check.

`tox list` lists the explicitly configured environments.
Optional generated environments from `tox --ansible list` are not an established compatibility matrix:
the lock-based runner selects the project's dependencies,
not arbitrary Ansible versions advertised by generated environment names.
Do not claim coverage of another combination without verifying the effective runtime
and recording its successful results.

Use plain pytest for unit tests and `tests/run_molecule.py` for Molecule scenarios.
The deprecated pytest-ansible dependency and wrapper are removed.

## Molecule Testing

Molecule scenarios are located in `extensions/molecule/` following the official Molecule documentation
for Ansible collections.

### Available Scenarios

- **fedora_minimal**: Tests the `fedora_minimal` role
- **default**: Default integration scenario

Use `extensions/molecule/default/` for shared lifecycle playbooks and the Fedora systemd fixture.
Run scenarios serially.
Container tests persist kernel policy without applying it to the shared host kernel.
Validate live kernel enforcement and a fresh SSH/SFTP connection separately on a disposable Fedora VM.

### Running Molecule Tests

```bash
# Run all discovered scenarios serially from the collection root
uv run --frozen python tests/run_molecule.py

# Via tox
tox run -e molecule

# Run only the fedora_minimal scenario
uv run --frozen python tests/run_molecule.py -s fedora_minimal

# Inspect discovered scenarios without starting containers
uv run --frozen python tests/run_molecule.py --list

# Control native Molecule presentation without changing lifecycle execution
uv run --frozen python tests/run_molecule.py -s fedora_minimal --report --no-command-borders
```

### Molecule Test Structure

```text
extensions/molecule/
├── config.yml               # Shared Molecule configuration
├── fedora_minimal/
│   ├── converge.yml         # Apply the role
│   ├── molecule.yml         # Scenario configuration
│   └── verify.yml           # Check effective configuration
└── default/
    ├── Containerfile        # Boot systemd without installing role prerequisites
    ├── inventory/hosts.yml  # Shared Podman instance
    ├── create.yml           # Build, start, and poll readiness
    ├── cleanup.yml          # Remove temporary test files
    ├── destroy.yml          # Remove containers
    ├── converge.yml
    ├── verify.yml
    └── molecule.yml
tests/
└── run_molecule.py          # Discover and run native CLI scenarios from the collection root
```

Run `tests/run_molecule.py` to list scenario files
and execute native Molecule serially from the collection root with runtime evidence and failure-only recovery.
Use this entry point instead of direct `molecule test` when those safeguards are required.

## Coverage Reports

### Viewing Local Reports

After running tests with coverage:

```bash
# Open HTML report in browser
open tests/output/coverage/html/index.html

# View XML report
cat tests/output/coverage/coverage.xml

# View JUnit test results
cat tests/output/junit/results.xml
```

### Understanding Coverage Metrics

- **Statements**: Total lines of executable code
- **Missing**: Lines not executed during tests
- **Coverage %**: Percentage of statements executed
- **Branch**: Conditional branches tested

### Coverage Thresholds

Currently, no minimum coverage thresholds are enforced.
This allows for incremental improvement while maintaining flexibility during development.

## CI/CD Testing

### GitHub Actions Workflows

Use `.github/workflows/tests.yml` as the authoritative CI entry point.
Run checks on pushes to `trunk`, all pull requests, and manual dispatch:

- Changelog validation on PRs only
- Build/import and Ansible-lint checks
- One containerized sanity job using locked ansible-core 2.22 and Python 3.15;
  no upstream-generated Ansible/Python matrix
- Full source-checkout unit suite with coverage in the Python 3.15 `coverage` job;
  no redundant collection-unit workflows
- Serial Podman integration tests through the reusable `.github/workflows/molecule.yml`

Use `uv sync --locked --group dev` in the sanity, coverage,
and Molecule jobs to reject configuration inconsistent with `uv.lock` without changing the lockfile.
Then use `uv run --frozen pytest tests/unit/` for units and `uv run --frozen python tests/run_molecule.py`
for scenarios to execute the installed dependency set.

Check out sanity sources under `ansible_collections/drts/casc`, as required by `ansible-test`.
Retain sanity reports from `tests/output/` even when checks fail.
Test newer supported versions by updating the lockfile and selected Python version;
do not treat the single tested combination as evidence for every version above the minimums.

Run `molecule.yml` manually when only container integration testing is needed.
Its only triggers are `workflow_call` and `workflow_dispatch`; it does not duplicate common checks.

Require `all_green` for the aggregate status.
Every dependency, including build/import, coverage, and Molecule, must succeed.
Failed, cancelled, or skipped checks block the gate; only changelog validation may be skipped outside PRs.
Test execution does not use `continue-on-error`.

Treat merge enforcement as a separate repository setting.
The read-only check on 2026-11-30 found no branch protection or effective rules for `trunk`.
Configure a required `all_green` status check only with repository-owner authorization.
Do not treat the latest hosted failures at `8a161933` as results for the local migration;
no hosted run has validated these unpushed changes.

### Viewing CI Coverage

Download `unit-coverage-and-junit` from the Actions run for unit HTML/XML coverage and JUnit results.
Download `molecule-logs-and-diagnostics`
for the full runner stdout/stderr transcript (`tests/output/molecule/molecule.log`)
and available pre-destruction container snapshots under `tests/output/molecule/<scenario>/`.
Use logs, diagnostics, and the runner exit status as the integration contract;
integration JUnit is deliberately removed.
Molecule `--report` controls console reporting, not XML or Python coverage.
Unit JUnit remains unchanged.
CI merges both output streams before `tee` and enables `pipefail` to retain a failed runner status.
Uploads are attempted even after scenario failure; they cannot turn failed tests green.
Coverage measures Python plugin execution, not role or container coverage.
PR comments and third-party test-report publishing are not configured.

Only superseded pull-request runs cancel each other.
Default-branch and manual runs use unique concurrency groups.
Artifact-only test jobs receive read-only repository permissions and do not persist checkout credentials.

**Merge enforcement remains an administrator action.**
A read-only GitHub check on 2026-11-29 found no classic protection or effective branch rules for `trunk`.
Configure a branch rule requiring the `all_green` status before merging.
The workflow's aggregate gate does not by itself prevent merges.
Hard cancellation, job timeout, and machine loss can also prevent teardown or diagnostic uploads;
normal-failure recovery does not guarantee recovery from those events.

## Test Directory Structure

```text
tests/
├── .gitignore               # Ignore test outputs
├── output/                  # Test outputs (gitignored)
│   ├── coverage/
│   │   ├── html/           # HTML coverage reports
│   │   └── coverage.xml    # XML coverage data
│   ├── junit/
│   │   └── results.xml     # Unit JUnit test results
│   └── molecule/
│       ├── molecule.log    # Complete CI runner stdout/stderr
│       └── <scenario>/     # Best-effort pre-destruction diagnostics
├── unit/                    # Unit tests
│   ├── __init__.py
│   ├── test_basic.py        # Actual sample filter output and mapping tests
│   ├── test_molecule_runner.py # Collection cwd, shared config, serial execution
│   ├── test_test_tooling.py # Coverage and tox configuration regressions
│   ├── test_ci_workflows.py # CI routing and aggregate gate regressions
│   ├── test_molecule_fixture.py
│   ├── test_verifier.py
│   ├── test_packages.py
│   ├── test_permissions.py
│   ├── test_aide.py
│   ├── test_sysctl.py
│   ├── test_ssh.py
│   └── test_ssh_connection_info.py
└── run_molecule.py          # Serial native Molecule CLI runner
```

The actual Molecule scenarios are located in `extensions/molecule/` following Ansible's official collection structure.

## Writing Tests

### Unit Tests

Create unit tests in `tests/unit/`:

```python
# tests/unit/test_my_feature.py
def test_with_fixture(tmp_path):
    """Test using pytest fixture."""
    test_file = tmp_path / "test.txt"
    test_file.write_text("content")
    assert test_file.read_text() == "content"
```

### Integration Tests

Add role assertions to `extensions/molecule/fedora_minimal/verify.yml`:

```yaml
# Tasks inside extensions/molecule/fedora_minimal/verify.yml
---
- name: Test my feature
  ansible.builtin.debug:
    msg: "Testing feature"

- name: Assert expected behavior
  ansible.builtin.assert:
    that:
      - condition_is_true
    fail_msg: "Test failed"
```

### Molecule Tests

Use native Molecule configuration and the serial runner; do not add pytest fixture/glue tests for scenarios.
To add a new Molecule scenario:

1. Create a new scenario directory in `extensions/molecule/my_new_scenario/`
2. Add `molecule.yml`, `converge.yml`, and optionally `verify.yml`
3. Run `uv run --frozen python tests/run_molecule.py --list` to verify discovery without lifecycle actions
4. Run `uv run --frozen python tests/run_molecule.py -s my_new_scenario` to validate the scenario

Keep runner safeguards covered by `tests/unit/test_molecule_runner.py`;
mock subprocesses rather than starting containers in unit tests.

## Troubleshooting

### Common Issues

#### 1. Coverage Reports Not Generated

**Problem**: No coverage data appears after running tests.

**Solution**:

```bash
# Ensure coverage is enabled
uv run pytest tests/unit/

# Check that tests actually ran
uv run pytest tests/ -v

# Verify output directory exists
ls -la tests/output/coverage/
```

#### 2. Molecule Container Fails to Start

**Problem**: Container exits with code 127 or "command not found".

**Solution**:

```bash
# Check Podman installation
podman --version

# Verify container image
podman pull registry.fedoraproject.org/fedora:43

# Check system init availability
podman run --rm registry.fedoraproject.org/fedora:43 /sbin/init --version
```

#### 3. Python Version Mismatch

**Problem**: Tests fail with "requires python >=3.15" error.

**Solution**:

```bash
# Check Python version
python3 --version

# Install Python 3.15+
# macOS:
brew install python@3.15

# Fedora:
sudo dnf install python3.15

# Update uv Python discovery
uv python list
```

#### 4. Tox Environment Issues

**Problem**: Tox fails to create virtual environments.

**Solution**:

```bash
# Remove existing tox environments
rm -rf .tox/

# Recreate with uv
tox run -e coverage --recreate

# Check tox configuration
tox config
```

#### 5. Import Errors in Tests

**Problem**: Tests fail with "No module named" errors.

**Solution**:

```bash
# Reinstall dependencies
uv sync --group dev --force

# Verify installation
uv run python -c "import pytest; print(pytest.__version__)"

# Check PYTHONPATH
uv run pytest --version
```

### Getting Help

- **Documentation**: Check Ansible collection documentation
- **Issues**: Report bugs on GitHub Issues
- **Discussions**: Join project discussions
- **Logs**: Check `.tox/*/log` for detailed error logs

## Best Practices

1. **Run tests locally** before pushing commits
2. **Keep tests fast** - use fixtures and mocks where appropriate
3. **Write descriptive test names** - explain what is being tested
4. **Use pytest markers** - categorize tests for selective execution
5. **Maintain coverage** - aim for high coverage on critical code paths
6. **Clean up test outputs** - the `tests/output/` directory is gitignored
7. **Update tests with code** - keep tests in sync with implementation
8. **Use tox for CI consistency** - ensure local and CI environments match

## Additional Resources

- [Ansible Collections Documentation](https://docs.ansible.com/ansible/latest/dev_guide/developing_collections.html)
- [Molecule Documentation](https://molecule.readthedocs.io/)
- [Pytest Documentation](https://docs.pytest.org/)
- [tox Documentation](https://tox.wiki/)
- [tox-ansible Documentation](https://ansible.readthedocs.io/projects/tox-ansible/)
- [Coverage.py Documentation](https://coverage.readthedocs.io/)
