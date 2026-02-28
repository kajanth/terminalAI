"""Main entry point for Terminal AI."""

import sys
from pathlib import Path


def _load_env() -> None:
    """Load .env configuration from all known locations.

    Priority order (later values win):
      1. ~/.config/tai/.env  — user-level config, always loaded regardless of CWD
      2. .env found by walking up from the current working directory
    """
    from dotenv import find_dotenv, load_dotenv

    # 1. User-level config: ~/.config/tai/.env
    #    This is the canonical location tai always reads so it works from any directory.
    user_cfg = Path.home() / ".config" / "tai" / ".env"
    if user_cfg.exists():
        load_dotenv(user_cfg, override=False)

    # 2. Project-level .env: walk up from CWD (overrides user config)
    project_env = find_dotenv(usecwd=True)
    if project_env:
        load_dotenv(project_env, override=True)


def main() -> int:
    """Main entry point."""
    _load_env()

    from terminal_ai.cli import create_cli
    from terminal_ai.config import reload_settings

    # Re-initialise settings now that env vars are fully loaded
    reload_settings()

    cli = create_cli()

    try:
        cli(standalone_mode=False)
        return 0
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 1
    except KeyboardInterrupt:
        print("\nAborted.")
        return 130
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
