#!/usr/bin/env python3
# generate_tests.py — CLI entry point for HTAF test generation
#
# Usage:
#   python generate_tests.py <tse_file> [--output <dir>] [--no-confirm]
#
# Example:
#   python generate_tests.py models/dab_standard/dab_standard.tse
#   python generate_tests.py models/dab_standard/dab_standard.tse --output tests/ --no-confirm
import argparse
import os
import sys

# Allow running from HTAF/ directory
sys.path.insert(0, os.path.dirname(__file__))

from generator.workflow import run


def main():
    parser = argparse.ArgumentParser(
        description="HTAF — HIL Test Automation Framework\n"
                    "Parses a Typhoon HIL .tse model and generates pytest test code.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "tse_file",
        help="Path to the .tse model file",
    )
    parser.add_argument(
        "--output", "-o",
        default=os.path.join(os.path.dirname(__file__), "tests"),
        help="Output directory for generated test files (default: HTAF/tests/)",
    )
    parser.add_argument(
        "--no-confirm",
        action="store_true",
        help="Skip confirmation prompt and generate immediately",
    )
    args = parser.parse_args()

    try:
        created = run(
            tse_path=args.tse_file,
            output_dir=args.output,
            confirm=not args.no_confirm,
        )
        sys.exit(0 if created else 1)
    except FileNotFoundError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(2)
    except KeyboardInterrupt:
        print("\n[HTAF] Interrupted.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
