---
description: 'Collection-specific safety and lifecycle constraints for Ansible content'
applyTo: 'roles/**,playbooks/**,extensions/molecule/**,requirements.yml,galaxy.yml,ansible.cfg'
---

# Ansible instructions

Read [AGENTS.md](../../AGENTS.md) for upstream guidance, configuration sources, and validation commands.
Read the affected role README and tests before changing its behavior or public variables.

## Preserve role safety

- Keep public role variables namespaced and defaults backward-compatible unless the requested change requires otherwise.
- Preserve idempotence and check-mode behavior;
  describe actual changes for command tasks with appropriate change conditions.
- Validate SSH configuration before replacement and preserve access guards, backups, Fedora includes,
  and system crypto policy.
  Treat successful local or Podman execution as insufficient evidence of a fresh SSH/SFTP connection.
- Preserve existing AIDE baselines; initialize only when no active baseline exists
  and skip initialization in check mode.
- Keep shared-kernel container tests from applying live host sysctl settings.
  Validate live kernel enforcement separately on disposable VMs.
- Keep secrets out of logs and diffs; apply restrictive permissions and suppress sensitive task output where needed.
- Scope platform support and CIS claims to implemented behavior and verification evidence.
  Do not broaden supported distributions merely to satisfy generic cross-platform guidance.

## Preserve test lifecycle

Use the native runner and test contracts in [TESTING.md](../../TESTING.md).
Keep shared inventory, collection-root configuration, and scenario execution serial.
Retain pre-destruction diagnostics and best-effort collection that cannot prevent teardown.
Preserve independently bounded fallback cleanup and destroy attempts without masking the original failure status.
Update role tests and safety documentation when changing these behaviors.
