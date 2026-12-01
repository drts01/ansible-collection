"""Reject additive or conditional group policies in the vendor include tree."""

import glob
import shlex
import sys
from pathlib import Path


def check_includes(patterns: list[str]) -> None:
    """Inspect every included file, even inside a currently inactive Match block."""
    pending = list(patterns)
    visited = set()
    while pending:
        pattern = pending.pop()
        # Do not guess at expansions that differ between Python and OpenSSH.
        if any(token in pattern for token in ("~", "%", "$")):
            message = "Consolidate SSH includes with dynamic paths before restricting groups"
            raise ValueError(message)
        # Path.glob differs for absolute patterns, dotfiles, and recursive wildcards.
        for filename in sorted(glob.glob(pattern)):  # noqa: PTH207
            path = Path(filename).resolve(strict=True)
            if path in visited:
                continue
            visited.add(path)
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                # Preserve embedded/quoted '#' in filenames. Inspect trailing comment
                # tokens conservatively rather than accidentally dropping a real path.
                fields = shlex.split(line, comments=False)
                if not fields:
                    continue
                # OpenSSH accepts both Keyword value and Keyword=value.
                keyword, separator, value = fields[0].partition("=")
                arguments = ([value] if separator and value else []) + fields[1:]
                if arguments and arguments[0].startswith("="):
                    arguments[0] = arguments[0][1:]
                    if not arguments[0]:
                        arguments = arguments[1:]
                if keyword.lower() == "allowgroups":
                    message = f"Consolidate included AllowGroups policy at {path}:{number}"
                    raise ValueError(message)
                if keyword.lower() == "include":
                    if not arguments:
                        message = f"Missing Include path at {path}:{number}"
                        raise ValueError(message)
                    pending.extend(str(Path("/etc/ssh") / argument) for argument in arguments)


if __name__ == "__main__":
    try:
        check_includes(["/etc/ssh/sshd_config.d/*.conf"])
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
