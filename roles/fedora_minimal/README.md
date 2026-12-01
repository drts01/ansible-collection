# Fedora Minimal Role

Secure baseline configuration for Fedora 43+ systems following CIS benchmark best practices.

## Requirements

- Ansible Core 2.20.2 or higher
- Target systems: Fedora 43+
- Python 3.9+ on target systems
- Network connectivity to Fedora repositories

## Role Variables

All variables use the `fedora_minimal_` prefix for clarity and namespace isolation.

### Package Management

`fedora_minimal_packages_install` (list, default: `['vim-enhanced', 'git', 'curl', 'aide']`)

- Configure additional packages to install on target systems.
- Always install `openssh-server`, `chrony`, `rsyslog`, `sudo`, `aide`, and `procps-ng`, even when overriding this list.
- Install `procps-ng` for `sysctl`, including persistence-only configuration in containers.

### SSH Hardening

- `fedora_minimal_ssh_port` (int, default: `22`) - SSH listening port
- `fedora_minimal_ssh_permit_root_login` (bool, default: `false`) - Allow root login (CIS 5.2.2)
- `fedora_minimal_ssh_password_authentication` (bool, default: `false`) - Allow password auth (CIS 5.2.4)
- `fedora_minimal_ssh_protocol` (int, default: `2`) - Compatibility option; current OpenSSH supports protocol 2 only
- `fedora_minimal_ssh_allowed_groups`
  (list, default: `[]`) - Opt in to literal SSH group restrictions; an empty list adds none

Preserve Fedora's `/etc/ssh/sshd_config.d/*.conf` include chain and system crypto policy.
Use the built-in SFTP subsystem rather than a distribution-specific executable path.
Existing restrictions in included fragments still apply.
When opting in to a group list, consolidate any included `AllowGroups` directives first,
including those inside nested `Match` blocks.
Reject conflicting group policies before writing configuration;
reject dynamic include paths that cannot be safely inspected.

### System Services

`fedora_minimal_services_enabled` (list, default: `['chronyd', 'rsyslog']`)

- System services to enable and start
- chronyd: NTP time synchronization
- rsyslog: Centralized system logging

### Baseline Security

- `fedora_minimal_security_aide_init`
  (bool, default: `true`) - Initialize `/var/lib/aide/aide.db.gz` after hardening only when no active baseline exists
- `fedora_minimal_security_apply_kernel_sysctl`
  (bool, default: `true`) - Apply kernel settings live; set `false` only
  for shared-kernel containers to persist configuration without touching the host kernel
- Additional security hardening via sysctl, limits, and file permissions

Preserve existing AIDE baselines.
Review legitimate changes and update baselines through a separate maintenance procedure.
Flush pending host handlers before recording the initial baseline.
This also runs handlers notified outside this role.

## CIS Benchmark Alignment

This role implements controls from CIS Fedora Linux Benchmark v1.0.0:

| Control ID | Task                      | Description                      |
| ---------- | ------------------------- | -------------------------------- |
| 5.2.2      | SSH disable root login    | Disable direct root SSH access   |
| 5.2.4      | SSH disable password auth | Require key-based authentication |
| 5.2.6      | SSH protocol version      | Enforce SSH protocol 2           |
| 2.1.x      | Time synchronization      | Install and enable chronyd       |
| 4.1.x      | System logging            | Install and enable rsyslog       |

See task names for complete CIS control mapping.

## Example Playbook

```yaml
---
- name: Configure Fedora baseline
  hosts: fedora_servers
  become: true

  roles:
    - role: drts.casc.fedora_minimal
      vars:
        fedora_minimal_packages_install:
          - vim-enhanced
          - git
          - curl
          - aide
        fedora_minimal_ssh_port: 22
        fedora_minimal_security_aide_init: true
```

## Testing

Run Molecule from the collection root against the Fedora 43 systemd fixture.
The fixture uses Podman transport, not SSH,
and checks persisted sysctl configuration without changing the shared kernel.
Run fixture chronyd with `-x` to disable clock control;
preserve Fedora's `!` ExecStart prefix so chronyd drops its own credentials.
Without that prefix, systemd credential setup can fail with `217/USER` and `Failed to keep CAP_SYS_ADMIN` in containers.
Do not grant extra container capabilities or change the production service to work around this fixture constraint.
Validate time synchronization, a fresh key-based SSH/SFTP connection,
and live sysctl enforcement separately on a disposable Fedora VM before production use.

Follow the prerequisites, serial lifecycle, and diagnostic guidance in [TESTING.md](../../TESTING.md).

```bash
# Run convergence, idempotence, verification, and teardown through the native runner
uv run --frozen python tests/run_molecule.py -s fedora_minimal

# Discover scenarios without lifecycle actions
uv run --frozen python tests/run_molecule.py --list
```

## Known Limitations

### SSH Lockout Risk

The role manages the complete `/etc/ssh/sshd_config` file.
Preserve console or out-of-band access.
For SSH and Paramiko connections, fail before replacing the file
when the current account would be excluded by the requested group list,
root login would be disabled for a root connection, password credentials
(including `--ask-pass`)
are supplied while password login would be disabled,
or the requested daemon port differs from the server-side port of the established connection.
Read `SSH_CONNECTION` without privilege escalation, including in check mode; fail closed when it is missing, malformed,
or contains ports outside `1..65535`.
Compare its fourth field with `fedora_minimal_ssh_port`, not the client transport variable `ansible_port`.
For example, forward client port `2222` to guest port `22` and set `fedora_minimal_ssh_port: 22`.
Keep these values distinct when using NAT or SSH port forwarding.

- Connect as a permitted non-root account with working public-key authentication.
- Stage firewall and SELinux port changes separately, then reconnect on the requested port.
- Explicitly enable the current authentication method when bootstrapping from root or password access;
  migrate to keys before disabling it.
- Test `--check` and then a fresh SSH/SFTP connection on a disposable VM.
- Retain the actual timestamped backup path reported by the role.

These guards detect common lockouts; they do not prove key validity or cover every vendor `Match`, `AllowUsers`,
or `DenyUsers` rule.
Local and container transports cannot prove that a remote login will succeed.

### AIDE Database Initialization

Initial AIDE database creation can take 10+ minutes on systems with many files.
Set `fedora_minimal_security_aide_init: false` to defer it, then enable it during a maintenance window.
Skip initialization in check mode.
Never replace an existing active baseline automatically.

### Performance Considerations

- Check mode may report false positives for service state changes
- AIDE initialization is idempotent (only runs once)
- All tasks use FQCN modules for clarity and compatibility

## Troubleshooting

### SSH Configuration Fails

If SSH configuration deployment fails:

1. Check template syntax: `sudo sshd -t -f /etc/ssh/sshd_config`
2. Follow [Recover SSH Access](#recover-ssh-access) using the actual backup reported by the role.
3. Validate the restored configuration before reloading SSH.

### AIDE Initialization Hangs

For large systems with many files:

1. Defer initial AIDE: `fedora_minimal_security_aide_init: false`.
2. Complete hardening, then re-enable initialization during a maintenance window.
3. For manual recovery, run `sudo aide --init` and review `/var/lib/aide/aide.db.new.gz` before activating it.
   Do not overwrite `/var/lib/aide/aide.db.gz` when it already exists; it is the trusted comparison baseline.

### Variables Not Applied

Apply the relevant precedence order, from lowest to highest:

1. Role defaults.
2. Inventory group variables, then host variables.
3. Play and role-invocation variables.
4. Extra variables supplied with `-e`.

## Rollback Procedures

### Undo Role Changes

Removing the role stops future enforcement; it does not undo any changes.
Restore prior SSH, sudo, shell, limits, and sysctl configuration from your configuration management or system backup.
Restore recorded file modes and service enablement explicitly.
Review installed packages before removing them; other applications may now depend on them.
Reapply the restored kernel settings only on a host whose kernel you own.

### Recover SSH Access

Use console, cloud recovery, or other out-of-band access when SSH is unavailable.
Keep any working session open while testing a new connection.

1. Read the actual timestamped `backup_file` path reported by the role.
   If unavailable, list candidates:

   ```bash
   sudo find /etc/ssh -maxdepth 1 -type f -name 'sshd_config.*~' -print
   ```

2. Set `backup_path` to the chosen existing backup, then validate and restore it:

   ```bash
   read -r -p 'Absolute path of the SSH backup: ' backup_path
   sudo test -f "$backup_path" &&
     sudo /usr/sbin/sshd -t -f "$backup_path" &&
     sudo cp --preserve=mode,ownership "$backup_path" /etc/ssh/sshd_config &&
     sudo restorecon /etc/ssh/sshd_config &&
     sudo /usr/sbin/sshd -t &&
     sudo systemctl reload-or-restart sshd
   ```

3. Verify a new SSH login and SFTP transfer before closing the recovery session.
   Restore changed include fragments separately; backing up the main file does not back up those fragments.

### Preserve the AIDE Baseline

Do not delete or regenerate the active database as a rollback step.
Run `sudo aide --check` against the retained baseline, review reported changes,
and restore trusted files or perform an explicitly approved baseline update.
A failed initialization may leave `aide.db.new.gz`;
a subsequent initialization retries it without replacing an active baseline.

## License

See collection LICENSE file

## Author

Ansible Collection Contributors
