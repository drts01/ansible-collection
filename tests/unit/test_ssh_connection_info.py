"""Check effective connection inspection without returning secrets."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from ansible.plugins.action import ActionBase

PATH = Path(__file__).resolve().parents[2] / "plugins/action/ssh_connection_info.py"
SPEC = importlib.util.spec_from_file_location("ssh_connection_info", PATH)
PLUGIN = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PLUGIN)


@pytest.mark.parametrize(
    ("option_password", "prompted_password", "supplied"),
    [(None, None, False), ("inventory-secret", None, True), (None, "prompted-secret", True)],
)
def test_inspect_effective_credentials(option_password, prompted_password, supplied) -> None:
    """Detect inventory and --ask-pass credentials while returning only a Boolean."""
    action = PLUGIN.ActionModule.__new__(PLUGIN.ActionModule)
    action._connection = Mock()
    action._connection.get_option.return_value = option_password
    action._play_context = SimpleNamespace(password=prompted_password)
    with patch.object(ActionBase, "run", return_value={}):
        assert action.run(task_vars={}) == {"changed": False, "password_supplied": supplied}
    action._connection.get_option.assert_called_once_with("password")
    assert action._supports_check_mode is True
