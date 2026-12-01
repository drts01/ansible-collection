# Copyright: (c) 2026, Carlos Meza <carlos@digitalr00ts.com>
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

"""Document the controller-side SSH connection inspection action."""

DOCUMENTATION = r"""
---
module: ssh_connection_info
short_description: Inspect whether the active SSH connection has a password
version_added: "1.0.0"
description:
  - Inspect the effective connection password, including passwords supplied through C(--ask-pass).
  - Return only whether a nonempty password was supplied, never the credential value.
  - Run entirely on the controller through the corresponding action plugin without changing the target.
options: {}
author:
  - Carlos Meza (@drts01)
extends_documentation_fragment:
  - ansible.builtin.action_common_attributes
attributes:
  action:
    description: Run entirely on the controller through the corresponding action plugin.
    support: full
  check_mode:
    support: full
  diff_mode:
    support: none
  platform:
    platforms: all
"""

EXAMPLES = r"""
- name: Inspect effective SSH credentials without exposing their values
  drts.casc.ssh_connection_info:
  register: ssh_connection_info
"""

RETURN = r"""
password_supplied:
  description: Whether the active connection or play context supplies a nonempty password.
  type: bool
  returned: always
  sample: false
"""
