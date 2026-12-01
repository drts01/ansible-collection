"""Persist bounded, allowlisted Podman diagnostics outside Molecule's ephemeral state."""

import os
import re
import selectors
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import suppress
from pathlib import Path

OUTPUT_ROOT = Path(__file__).resolve().parents[3] / "tests/output/molecule"
OUTPUT_LIMIT = 65_536
COMMAND_TIMEOUT = 20


def _capture(command: list[str]) -> tuple[str, bytes]:
    """Drain fixed-size pipe chunks into a bounded tail until EOF or a deadline."""
    tail = bytearray()
    deadline = time.monotonic() + COMMAND_TIMEOUT
    try:
        with subprocess.Popen(  # noqa: S603
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            shell=False,
            start_new_session=True,
        ) as process:
            assert process.stdout is not None  # noqa: S101
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    while selector.get_map():
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise subprocess.TimeoutExpired(command, COMMAND_TIMEOUT)
                        for key, _events in selector.select(remaining):
                            chunk = os.read(key.fd, 16_384)
                            if not chunk:
                                selector.unregister(key.fileobj)
                                break
                            tail.extend(chunk)
                            del tail[:-OUTPUT_LIMIT]
                returncode = process.wait(timeout=max(0, deadline - time.monotonic()))
                status = f"exit code {returncode}"
            finally:
                # A descendant may keep stdout open after the leader exits.
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()
    except (OSError, subprocess.TimeoutExpired) as error:
        status = type(error).__name__
    return status, bytes(tail)


def collect(container: str, scenario: str) -> None:
    """Collect logs and selected state fields without exposing full inspect or environments."""
    scenario = re.sub(r"[^a-zA-Z0-9_-]", "_", scenario)
    container_label = re.sub(r"[^a-zA-Z0-9_-]", "_", container)
    directory = OUTPUT_ROOT / scenario
    directory.mkdir(parents=True, exist_ok=True)
    destination = Path(tempfile.mkdtemp(prefix=f"{container_label}-", dir=directory))
    commands = {
        "logs": ["podman", "logs", "--tail", "200", "--", container],
        "state": [
            "podman",
            "inspect",
            "--format",
            "{{.State.Status}} {{.State.ExitCode}} {{.State.OOMKilled}}",
            "--",
            container,
        ],
    }
    for label, command in commands.items():
        status, data = _capture(command)
        (destination / f"{label}.log").write_bytes(status.encode() + b"\n" + data)


if __name__ == "__main__":
    collect(sys.argv[1], sys.argv[2])
