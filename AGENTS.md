# Agent instructions

## Scope and sources

Work on the `drts.casc` Ansible collection, not a general-purpose application scaffold.
Follow the [upstream Ansible agent guidelines](https://raw.githubusercontent.com/ansible/ansible-creator/refs/heads/main/docs/agents.md).
Read these scoped instructions before changing their subject areas, even when the editor does not load them automatically:

- [Ansible instructions](.github/instructions/ansible.instructions.md): roles, playbooks, templates, and Molecule lifecycle.
- [Python instructions](.github/instructions/python.instructions.md): collection plugins, Python helpers, and tests.

Read `pyproject.toml`, `.python-version`, `uv.lock`, and `tox.toml` for runtime and dependency requirements.
Read `mise.toml`, `.pre-commit-config.yaml`, and `.config/` for active tools and formatting rules.
Report conflicts between guidance and checked-in configuration rather than introducing a second convention.
Keep tool versions and formatting settings in configuration, not duplicated in instruction files.

## Validation and evidence

- Install declared test dependencies with `uv sync --locked --group dev --group build`.
- Run source-checkout unit tests with `uv run --frozen pytest tests/unit/`.
- Check scenario selection without lifecycle actions with `uv run --frozen python tests/run_molecule.py --list`.
- Run container-backed tests through `uv run --frozen python tests/run_molecule.py`, selecting a scenario with `-s` when needed.
  Use disposable test resources and the prerequisites in `TESTING.md`; never validate roles against workstation or production inventory.
- Preserve the runner's serial execution, runtime evidence, primary exit status, bounded recovery, and diagnostic artifacts.
- Run relevant hooks with `mise exec -- prek run --files` followed by the changed paths.
  Hooks may format files; review their changes and preserve unrelated user edits.
- Follow `TESTING.md` for report locations, integration limits, and optional tox commands.
  Distinguish passing unit tests and action-free discovery from successful container or VM validation.
- Record executed commands, actual results, and untested paths. Report existing failures separately from regressions.

## Workflow shell

Use each workflow step's declared shell; Bash workflow code need not be rewritten as POSIX shell.
Quote expansions, preserve pipeline failures with `pipefail` when piping test output through `tee`, and retain stderr.
Keep owned workflow permissions read-only unless a job demonstrably needs more access.
Preserve job deadlines and unconditional failure-artifact upload attempts.

## Documentation

Update affected usage and safety guidance alongside behavior changes.
Use imperative procedures, descriptive headings, language-tagged code fences, and repository-relative links.
Keep root usage in `README.md`, testing contracts in `TESTING.md`, and role-specific behavior in the role README.
Reference these sources instead of copying their contents into more guides.
Use configured Markdown checks; add front matter or a site generator only when the existing publishing path requires it.
Describe CIS alignment only to the extent supported by implemented controls and verification evidence.
