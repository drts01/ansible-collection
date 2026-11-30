# CI Validation

## Purpose

Define the automated checks and evidence required to evaluate collection changes.
Leave workflow layout, action versions, installers, and report presentation to implementation configuration.

## Requirements

### Requirement: Automatic and manual validation

CI SHALL run collection validation for pull requests and pushes to the default branch and support manual execution.
Validation SHALL include build/import checks, lint, sanity checks, unit tests with Python coverage,
and container integration tests.

#### Scenario: Validate a collection change

- **WHEN** a pull request is opened or updated, or code is pushed to the default branch
- **THEN** CI SHALL schedule all required validation checks
- **AND** integration checks SHALL NOT require another validation check to finish before they can start

#### Scenario: Run validation manually

- **WHEN** a contributor manually triggers validation for a selected branch
- **THEN** CI SHALL validate that branch without requiring a pull request

### Requirement: Reproducible test dependencies

CI SHALL install unit and integration test dependencies from the committed dependency lockfile without updating it
or silently resolving a different dependency set.

#### Scenario: Install locked dependencies

- **WHEN** CI prepares unit or integration tests
- **THEN** installation SHALL consume the committed lockfile
- **AND** fail if the dependency configuration cannot be satisfied by that lockfile

### Requirement: Fail-closed aggregate status

CI SHALL provide an aggregate status that requires successful build/import, lint, sanity, unit, and integration checks.
The repository SHALL require that status before merging pull requests.

#### Scenario: Reject incomplete validation

- **WHEN** any required check fails, is cancelled, or is skipped
- **THEN** the aggregate status SHALL NOT succeed
- **AND** report publishing SHALL NOT mask test failures

#### Scenario: Apply event-specific checks

- **WHEN** CI runs outside a pull request
- **THEN** changelog validation MAY be skipped without blocking the aggregate status
- **AND** changelog validation SHALL be required for pull requests

### Requirement: Inspectable results and failure diagnostics

CI SHALL preserve generated HTML and XML Python coverage reports and machine-readable unit and integration test results
as downloadable artifacts, including available reports after test failure.
CI SHALL preserve integration execution output and available container diagnostics when integration tests fail.

#### Scenario: Inspect a failed integration run

- **WHEN** an integration test fails
- **THEN** CI SHALL retain execution output identifying the failing phase
- **AND** collect available container diagnostics before scenario resources are destroyed
- **AND** attempt to upload those diagnostics even if tests failed or no test-results file was generated

#### Scenario: Publish successful results

- **WHEN** tests succeed
- **THEN** contributors SHALL be able to download generated reports from the run
- **AND** PR comments, third-party test publishing, and coverage-delta summaries SHALL NOT be required

### Requirement: Bounded execution

CI SHALL bound test-job execution with timeouts
and cancel superseded pull-request runs without cancelling other default-branch runs.

#### Scenario: Update a pull request

- **WHEN** a newer validation run starts for the same pull request
- **THEN** CI SHALL cancel its superseded in-progress run

#### Scenario: Validate successive default-branch commits

- **WHEN** validation runs overlap for different default-branch commits
- **THEN** those runs SHALL NOT cancel each other

### Requirement: Least-privilege test execution

CI SHALL grant test jobs only the repository permissions required to check out code and publish their results.

#### Scenario: Run artifact-only tests

- **WHEN** a test job only reads repository content and uploads workflow artifacts
- **THEN** that job SHALL NOT receive repository-content or pull-request write permissions
