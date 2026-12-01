# Copyright: (c) 2026, Carlos Meza <carlos@digitalr00ts.com>
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

"""Inspect effective SSH credentials without exposing their values to tasks."""

from ansible.plugins.action import ActionBase


class ActionModule(ActionBase):
    """Expose only whether the active connection was supplied a password."""

    _supports_check_mode = True
    _supports_async = False
    _VALID_ARGS = frozenset()

    def run(self, tmp: str | None = None, task_vars: dict[str, object] | None = None) -> dict[str, object]:
        """Include prompted passwords, which are absent from inventory variables."""
        result = super().run(tmp, task_vars)
        result.update(
            changed=False,
            password_supplied=bool(self._connection.get_option("password") or self._play_context.password),
        )
        return result
