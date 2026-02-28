"""Helper utility functions."""

import os
import platform
import re
import shutil


def get_os_info() -> dict:
    """Get information about the operating system.

    Returns:
        Dictionary with OS information
    """
    return {
        "system": platform.system(),
        "release": platform.release(),
        "version": platform.version(),
        "machine": platform.machine(),
        "processor": platform.processor(),
    }


def get_shell_info() -> dict:
    """Get information about the current shell.

    Returns:
        Dictionary with shell information
    """
    shell = os.environ.get("SHELL", "/bin/sh")
    shell_name = os.path.basename(shell)

    return {
        "path": shell,
        "name": shell_name,
        "version": _get_shell_version(shell),
    }


def _get_shell_version(shell_path: str) -> str | None:
    """Get the version of a shell.

    Args:
        shell_path: Path to the shell

    Returns:
        Version string or None
    """
    import subprocess

    try:
        result = subprocess.run(
            [shell_path, "--version"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            # Extract first line which usually contains version
            return result.stdout.split("\n")[0].strip()
    except Exception:
        pass
    return None


def sanitize_command(command: str) -> str:
    """Sanitize a command string.

    Removes potentially dangerous patterns and normalizes whitespace.

    Args:
        command: Command to sanitize

    Returns:
        Sanitized command
    """
    # Remove any markdown code block markers
    command = re.sub(r"^```\w*\n?", "", command)
    command = re.sub(r"\n?```$", "", command)

    # Remove leading/trailing whitespace
    command = command.strip()

    # Normalize multiple spaces
    command = re.sub(r" +", " ", command)

    return command


def is_safe_command(command: str) -> tuple[bool, str | None]:
    """Check if a command is considered safe to execute.

    Args:
        command: Command to check

    Returns:
        Tuple of (is_safe, reason if unsafe)
    """
    # Patterns that are potentially dangerous
    dangerous_patterns = [
        (r"rm\s+-rf\s+/\s*$", "Removes entire filesystem"),
        (r"rm\s+-rf\s+/\*", "Removes all files in root"),
        (r">\s*/dev/sd[a-z]", "Overwrites disk device"),
        (r"dd\s+if=.*of=/dev/sd[a-z]", "Overwrites disk device"),
        (r"mkfs\.", "Formats filesystem"),
        (r":\(\)\s*{\s*:\|:&\s*}\s*;:", "Fork bomb"),
        (r"chmod\s+-R\s+777\s+/", "Makes entire filesystem world-writable"),
        (r"curl.*\|\s*(ba)?sh", "Pipes remote script to shell"),
        (r"wget.*\|\s*(ba)?sh", "Pipes remote script to shell"),
    ]

    for pattern, reason in dangerous_patterns:
        if re.search(pattern, command):
            return False, reason

    return True, None


def command_exists(command: str) -> bool:
    """Check if a command exists on the system.

    Args:
        command: Command name to check

    Returns:
        True if command exists
    """
    return shutil.which(command) is not None


def get_command_path(command: str) -> str | None:
    """Get the full path to a command.

    Args:
        command: Command name

    Returns:
        Full path or None
    """
    return shutil.which(command)


def parse_command(command: str) -> dict:
    """Parse a command into its components.

    Args:
        command: Command string

    Returns:
        Dictionary with command, args, etc.
    """
    import shlex

    try:
        parts = shlex.split(command)
    except ValueError:
        # Fall back to simple split if shlex fails
        parts = command.split()

    if not parts:
        return {"command": "", "args": [], "raw": command}

    return {
        "command": parts[0],
        "args": parts[1:],
        "raw": command,
    }
