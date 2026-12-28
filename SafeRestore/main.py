"""Entry point for the SafeRestore desktop application."""

import argparse

from saferestore.app import run, run_scheduled_backup


def main() -> None:
    parser = argparse.ArgumentParser(description="SafeRestore backup application")
    parser.add_argument(
        "--backup-source",
        type=int,
        help="Create one backup for this source id and exit",
    )
    parser.add_argument(
        "--console",
        action="store_true",
        help="Use the text menu instead of the window",
    )
    arguments = parser.parse_args()
    if arguments.backup_source is None:
        run(use_console=arguments.console)
        return
    run_scheduled_backup(arguments.backup_source)


if __name__ == "__main__":
    main()
