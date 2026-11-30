# Collection Testing

## Purpose

Define the collection's testing guarantees independently of test runners, configuration formats,
and dependency versions.
Keep executable commands and prerequisites in [TESTING.md](../../../TESTING.md).

## Requirements

### Requirement: Container-free unit validation

The testing system SHALL provide a unit-test entry point that runs without starting containers
or changing managed hosts.

#### Scenario: Run unit checks

- **WHEN** a contributor runs the documented unit-test command from a source checkout
- **THEN** the system SHALL execute the collection's unit tests without requiring a container runtime
- **AND** a failing test SHALL produce a non-zero exit status

### Requirement: Integration scenario execution

The testing system SHALL discover all configured Molecule scenarios and support selecting an individual scenario.

#### Scenario: Run all scenarios

- **WHEN** a contributor runs the documented integration-test command
- **THEN** the system SHALL execute every discovered scenario using its configured test sequence
- **AND** report each scenario's result separately
- **AND** return a non-zero exit status if any scenario fails

#### Scenario: Select one scenario

- **WHEN** a contributor selects a scenario using the documented test-selection mechanism
- **THEN** the system SHALL execute only that scenario

### Requirement: Scenario resource lifecycle

The testing system SHALL clean up scenario resources after success or test failure
and prevent concurrent scenarios from modifying the same shared resources.

#### Scenario: Finish a scenario

- **WHEN** a scenario succeeds or a test phase fails during normal execution
- **THEN** the system SHALL attempt cleanup and destruction of resources created by that scenario
- **AND** report any cleanup or destruction failure as a failed scenario
- **AND** cleanup SHALL NOT turn a failed scenario into a successful result

#### Scenario: Share integration resources

- **WHEN** scenarios use the same container or other mutable resources
- **THEN** the system SHALL execute those scenarios serially

### Requirement: Meaningful Python coverage

The testing system SHALL measure the collection's Python plugin source, exclude test code, and produce HTML, XML,
and terminal coverage reports alongside machine-readable test results.
Python coverage SHALL NOT be presented as coverage of Ansible role tasks or container behavior.

#### Scenario: Inspect coverage

- **WHEN** unit tests complete with coverage enabled
- **THEN** the reports SHALL identify measured source files and unexecuted lines
- **AND** the reports SHALL be available at the locations documented in TESTING.md

### Requirement: Explicit compatibility validation

The project SHALL document the Python and Ansible combinations it claims to test
and distinguish tested combinations from unverified compatibility claims.

#### Scenario: Execute a compatibility environment

- **WHEN** a test environment claims to validate a particular Python and Ansible combination
- **THEN** the effective interpreter and Ansible versions SHALL match that combination
- **AND** test results SHALL identify the combination that actually ran

### Requirement: Contributor testing instructions

The project SHALL maintain contributor instructions for prerequisites, dependency installation,
unit and integration test execution, scenario selection, report inspection, and troubleshooting.

#### Scenario: Follow the testing guide

- **WHEN** a contributor reads TESTING.md
- **THEN** the guide SHALL distinguish container-free checks from container integration checks
- **AND** explain the limits of container validation and any required host or VM validation
