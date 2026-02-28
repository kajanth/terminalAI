"""Auto-discovery and loading of user plugins from ~/.config/tai/plugins/."""

import importlib.util
import sys
from pathlib import Path

from terminal_ai.plugins.base import BasePlugin


def discover_plugins(plugin_dir: Path | None = None) -> list[BasePlugin]:
    """Scan a directory for Python files and load any BasePlugin subclasses found.

    By default scans ``~/.config/tai/plugins/*.py``.  Files that fail to import
    are reported as warnings but do not crash the application.

    Args:
        plugin_dir: Directory to scan.  Defaults to ``~/.config/tai/plugins``.

    Returns:
        List of instantiated plugin objects ready to register.
    """
    if plugin_dir is None:
        plugin_dir = Path.home() / ".config" / "tai" / "plugins"

    if not plugin_dir.exists():
        return []

    loaded: list[BasePlugin] = []

    for py_file in sorted(plugin_dir.glob("*.py")):
        module_name = f"_tai_user_plugin_{py_file.stem}"
        try:
            spec = importlib.util.spec_from_file_location(module_name, py_file)
            if spec is None or spec.loader is None:
                continue

            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)  # type: ignore[union-attr]

            for attr_name in dir(module):
                obj = getattr(module, attr_name)
                if (
                    isinstance(obj, type)
                    and issubclass(obj, BasePlugin)
                    and obj is not BasePlugin
                ):
                    instance = obj()
                    loaded.append(instance)

        except Exception as exc:  # noqa: BLE001
            from rich.console import Console

            Console().print(
                f"[yellow]Warning: could not load plugin '{py_file.name}': {exc}[/yellow]"
            )

    return loaded
