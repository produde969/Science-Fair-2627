"""Command-line entry point for afprep."""
import argparse
from pathlib import Path

from .audit import audit


def main() -> None:
    parser = argparse.ArgumentParser(prog="afprep")
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("audit", help="inventory local LTAFDB records")
    command.add_argument("directory", type=Path)
    command.add_argument("--out", required=True, type=Path)
    command.add_argument("--subject-map", type=Path, help="verified record_id,subject_id CSV")
    args = parser.parse_args()
    try:
        audit(args.directory, args.out, args.subject_map)
    except (ValueError, OSError) as error:
        parser.exit(1, f"Audit failed: {error}\n")
    print(f"Audit saved to {args.out}")


if __name__ == "__main__":
    main()
