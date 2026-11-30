# Specification Scope

Keep active specs focused on observable guarantees that must survive changes to testing tools and workflow layout.
Treat specs as requirements, not evidence that every requirement is implemented.

## Active contracts

- [Collection testing](specs/collection-testing/spec.md): unit and scenario execution, resource lifecycle,
  Python coverage, compatibility validation, and contributor instructions.
- [CI validation](specs/ci-validation/spec.md): automatic checks, locked dependencies, merge gating,
  diagnostic artifacts, execution bounds, and test-job permissions.

Use [TESTING.md](../TESTING.md) for contributor commands and troubleshooting.
Use project configuration and the lockfile for dependency selections, tool versions, report paths, and runner settings.
Use regression tests to verify implementation behavior rather than duplicating every setting in a spec.
These testing contracts do not specify Fedora hardening outcomes or establish that those outcomes have been verified.

## Superseded specifications

The two active contracts replace the following capability specs:

- `github-actions-coverage` and `github-actions-molecule-tests`: consolidate into CI validation.
- `pytest-coverage-config` and `pytest-molecule-integration`: consolidate into collection testing and CI reporting.
- `testing-documentation`: retain a concise contributor-instructions requirement in collection testing.
- `tox-test-environments`: retain execution and compatibility guarantees; leave commands in TESTING.md.
- `pyproject-dependencies`: retain locked CI dependencies; leave package declarations in project configuration.
- `tox-ansible-toml-config` and `tox-uv-integration`: retire completed migration and tool-specific prescriptions.

Preserve the original specs and rationale in the archived
[collection-testing change](changes/archive/2026-02-22-modernize-collection-testing/) and
[Molecule-testing change](changes/archive/2026-02-22-modernize-molecule-tests/).
Do not treat archived requirements as additional active obligations.
Tool-specific filenames, legacy requirements shims, installer speed targets,
and mandatory PR-comment publishing are no longer part of the active contracts.

## Implementation and verification

Implement the contracts through existing pytest, tox, Molecule, and CI entry points:

- Align tox bootstrap with the selected plugin distribution and install the required dependency groups.
- Validate effective Python and Ansible versions against project constraints and record them in pytest and JUnit output.
- Guard shared scenarios against worker and option overrides; recover cleanup and destruction independently on failure.
- Preserve bounded pre-destruction container diagnostics and upload them with the CI execution transcript.
- Reject stale dependency lockfiles, cancel only superseded PR runs, and restrict artifact-only jobs to read access.

Local unit validation and the tox coverage environment passed with Python 3.14.4 and ansible-core 2.22.0.
A selected `fedora_minimal` integration run failed during convergence because `chronyd` could not start.
The failed run preserved diagnostic snapshots and removed the scenario container; it did not establish role correctness.

Retain these outstanding requirements and verification limits:

- Configure merge enforcement: a read-only GitHub check on 2026-11-29 found no classic protection
  or effective branch rules for `trunk`.
  Require the `all_green` check through repository administration; no settings were changed here.
- Resolve the integration service failure and verify both scenarios successfully on a suitable container host.
- Verify Actions event routing, cancellation, and uploaded artifacts in an actual workflow run.
- Do not claim a broader Python/Ansible matrix from generated environment names;
  only the locked combination was unit-tested.
- Review bounds on externally maintained reusable jobs separately; owned test jobs have explicit timeouts.
- Plan migration away from pytest-ansible's deprecated Molecule wrapper before its removal.

No guarantee of parallel tox environment execution is retained.
Keep scenarios sharing mutable resources serial;
isolate report outputs before claiming support for parallel test suites.

## Change record

- 2026-11-29: Consolidate nine tooling-oriented specs into two behavioral contracts to remove obsolete migration
  requirements and duplication while retaining testing guarantees.
  Preserve archived change records unchanged.
- 2026-11-29: Implement local and CI contract controls, record locked-runtime unit validation,
  and distinguish verified failure recovery from outstanding integration and repository-administration requirements.
