# Testing Guide

This document provides comprehensive information on testing the `drts.casc` Ansible collection.

Consult the [testing specification index](openspec/README.md) for behavioral requirements and outstanding gaps.
Use this guide for commands and troubleshooting; use project configuration for exact tool and dependency settings.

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

- **Python 3.14**: Required for running tests (specified in .python-version)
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

# Run only integration tests
uv run pytest tests/integration/ --no-cov -v
```

### Quick Reference: When to Use Each Command

| Command | Use Case | When to Run |
|---------|----------|-------------|
| `tox run -e sanity` | Quick validation of code standards | Before committing changes |
| `tox run -e lint` | Ansible-lint checks | After modifying playbooks/roles |
| `tox run -e coverage` | Source-checkout unit tests with coverage | Before pushing to remote |
| `tox run -e molecule` | Integration tests with containers | After role/playbook changes |
| `tox list` | See all available environments | When exploring test options |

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

- **HTML**: `tests/output/coverage/html/index.html` - Interactive browseable report
- **XML**: `tests/output/coverage/coverage.xml` - For CI/CD integration
- **Terminal**: Immediate feedback with missing lines highlighted
- **JUnit**: `tests/output/junit/results.xml` - Test execution results

## Tox Environments

This project uses [tox](https://tox.wiki/) with [tox-ansible](https://ansible.readthedocs.io/projects/tox-ansible/) and [tox-uv](https://github.com/tox-dev/tox-uv) for test automation.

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

**Note**: This runs with `--local` flag for fast execution without Docker. CI runs containerized sanity tests for consistency. Most checks will be identical, but there may be minor environment differences.

**To match CI exactly** (requires Docker/Podman):
```bash
ansible-test sanity --docker default -v
```

### Molecule Environment

Run Molecule scenarios via pytest integration:

```bash
tox run -e molecule

# Run only the fedora_minimal scenario
tox run -e molecule -- -k fedora_minimal
```

**Note**: The molecule environment runs `tests/integration/` using pytest-ansible discovery in `extensions/molecule/`.
The runner normalizes `parent_directory` to the collection root before `.test()`,
enabling collection discovery and the shared `extensions/molecule/config.yml`.
Keep execution serial: the runner rejects multiple xdist workers and `MOLECULE_OPTS` overrides of scenario selection
or lifecycle execution.
Only `--report`, `--no-report`, `--command-borders`, and `--no-command-borders` are accepted in `MOLECULE_OPTS`.

On scenario failure, the runner attempts fallback cleanup and destruction independently,
with a 120-second timeout per action.
Recovery failures are attached to the original failure rather than replacing it.
Shared lifecycle tasks collect container logs and selected state fields before destruction;
diagnostics use a 20-second deadline per command and retain the final 64 KiB of each output.
Inspect `tests/output/molecule/<scenario>/` for snapshots.
Diagnostic collection is best effort and does not prevent destruction.

## Runtime Compatibility

The locked tooling targets Python 3.14 and ansible-core 2.22.0.
Unit validation has passed locally on Python 3.14.4 with that Ansible version.
A selected `fedora_minimal` integration run failed during convergence because `chronyd` could not start; failure status,
diagnostic capture, and container removal were verified.
This is not evidence that the collection roles pass integration tests or
that the full declared Ansible support range has been tested.

Pytest checks its effective interpreter and installed ansible-core against `pyproject.toml` before running tests.
The session header and JUnit suite properties record the actual Python version, interpreter path, and Ansible version.
A mismatched runtime fails before test execution;
refresh the environment with the locked installation command rather than bypassing the check.

`tox list` lists the explicitly configured environments. Optional generated environments from `tox --ansible list` are not an established compatibility matrix: the lock-based runner selects the project's dependencies, not arbitrary Ansible versions advertised by generated environment names. Do not claim coverage of another combination without verifying the effective runtime and recording its successful results.

The current pytest-ansible release deprecates its Molecule wrapper.
Keep the wrapper while it remains supported;
plan a separate migration to the Molecule CLI or tox-ansible before that API is removed.

## Molecule Testing

Molecule scenarios are located in `extensions/molecule/` following the official Molecule documentation for Ansible collections.

### Available Scenarios

- **fedora_minimal**: Tests the `fedora_minimal` role
- **default**: Default integration scenario

Use `extensions/molecule/default/` for shared lifecycle playbooks and the Fedora systemd fixture.
Run scenarios serially. Container tests persist kernel policy without applying it to the shared host kernel.
Validate live kernel enforcement and a fresh SSH/SFTP connection separately on a disposable Fedora VM.

### Running Molecule Tests

```bash
# Via pytest (recommended) - uses pytest-ansible's auto-discovery
uv run pytest tests/integration/ --no-cov -v

# Via tox
tox run -e molecule

# Run only the fedora_minimal scenario
uv run --frozen pytest tests/integration/ --no-cov -v -k fedora_minimal

# Inspect discovered scenarios without starting containers
uv run --frozen pytest tests/integration/ --collect-only --no-cov -q

# Direct Molecule command from the collection root (auto-loads shared config)
molecule test -s fedora_minimal
```

### Molecule Test Structure

```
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
tests/integration/
├── __init__.py
└── test_integration.py      # Run discovered scenarios from the collection root
```

**How it works**: The `tests/integration/test_integration.py` file uses pytest-ansible's `molecule_scenario` fixture, which automatically discovers all scenarios in `extensions/molecule/` and runs them as parameterized tests.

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

Currently, no minimum coverage thresholds are enforced. This allows for incremental improvement while maintaining flexibility during development.

## CI/CD Testing

### GitHub Actions Workflows

Use `.github/workflows/tests.yml` as the authoritative CI entry point. Run checks on pushes to `trunk`, all pull requests, and manual dispatch:

- Changelog validation on PRs only
- Build/import, Ansible-lint, and sanity checks
- Full source-checkout unit suite with coverage in the Python 3.14 `coverage` job; no redundant collection-unit workflows
- Serial Podman integration tests through the reusable `.github/workflows/molecule.yml`

Use `uv sync --locked --group dev` in the coverage
and Molecule jobs to reject configuration inconsistent with `uv.lock` without changing the lockfile.
Then use `uv run --frozen pytest` to execute the installed dependency set.

Run `molecule.yml` manually when only container integration testing is needed. Its only triggers are `workflow_call` and `workflow_dispatch`; it does not duplicate common checks.

Require `all_green` for the aggregate status. Every dependency, including build/import, coverage, and Molecule, must succeed. Failed, cancelled, or skipped checks block the gate; only changelog validation may be skipped outside PRs. Test execution does not use `continue-on-error`.

### Viewing CI Coverage

Download `unit-coverage-and-junit` from the Actions run for unit HTML/XML coverage and JUnit results.
Download `molecule-junit-results` for integration JUnit results, the pytest transcript,
and available pre-destruction container snapshots under `tests/output/molecule/`.
Uploads are attempted even after test failure or when JUnit is missing; they cannot turn failed tests green.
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

```
tests/
├── .gitignore               # Ignore test outputs
├── output/                  # Test outputs (gitignored)
│   ├── coverage/
│   │   ├── html/           # HTML coverage reports
│   │   └── coverage.xml    # XML coverage data
│   └── junit/
│       └── results.xml     # JUnit test results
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
└── integration/             # Integration tests (Molecule via pytest-ansible)
    ├── __init__.py
    └── test_integration.py  # Uses molecule_scenario fixture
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

Molecule scenarios are tested using pytest-ansible's `molecule_scenario` fixture in `tests/integration/test_integration.py`:

```python
# tests/integration/test_integration.py
from pathlib import Path

from pytest_ansible.molecule import MoleculeScenario

def test_integration(molecule_scenario: MoleculeScenario) -> None:
    """Run molecule for each scenario.
    
    Args:
        molecule_scenario: The molecule scenario object
    """
    molecule_scenario.parent_directory = Path(__file__).resolve().parents[2]
    proc = molecule_scenario.test()
    assert proc.returncode == 0
```

The `molecule_scenario` fixture automatically discovers all scenarios in `extensions/molecule/` and parameterizes the test. To add a new Molecule scenario:

1. Create a new scenario directory in `extensions/molecule/my_new_scenario/`
2. Add `molecule.yml`, `converge.yml`, and optionally `verify.yml`
3. The test will automatically discover and run the new scenario

**Note**: pytest-ansible handles the parameterization automatically - no need to create individual test files for each scenario.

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

**Problem**: Tests fail with "requires python >=3.14" error.

**Solution**:
```bash
# Check Python version
python3 --version

# Install Python 3.14+
# macOS:
brew install python@3.14

# Fedora:
sudo dnf install python3.14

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
