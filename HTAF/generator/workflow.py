# generator/workflow.py — orchestrates TSE → pytest workflow
import os
import sys
from hil.analyzer import parse_tse, summarize, ParsedTSE
from generator.test_generator import generate_all
from generator.exporter import write_tests
from generator.validator import validate_all
from config.loader import load_config


def run(tse_path: str, output_dir: str, confirm: bool = True) -> list:
    """
    Full TSE -> pytest workflow.

    Steps:
      1. Parse TSE file
      2. Print summary and wait for user confirmation (if confirm=True)
      3. Generate test file contents
      4. Write files to output_dir

    Returns:
        List of created file paths.
    """
    if not os.path.isfile(tse_path):
        raise FileNotFoundError(f"TSE file not found: {tse_path}")

    print(f"\n[HTAF] Parsing: {tse_path}")
    parsed = parse_tse(tse_path)

    print("\n[HTAF] Parsed summary:")
    print(summarize(parsed))

    if confirm:
        answer = input("\nProceed with test generation? [Y/n]: ").strip().lower()
        if answer not in ("", "y", "yes"):
            print("[HTAF] Aborted.")
            return []

    cfg = load_config(parsed.model_name)
    print(f"\n[HTAF] Config loaded for model '{parsed.model_name}'")
    files = generate_all(parsed, cfg)

    # Validate generated code
    vr = validate_all(files, parsed)
    print(f"\n[HTAF] {vr.summary()}")
    for issue in vr.errors:
        print(f"  \033[91m{issue}\033[0m")
    for issue in vr.warnings:
        print(f"  \033[93m{issue}\033[0m")

    print(f"\n[HTAF] Generating {len(files)} files -> {output_dir}")
    created = write_tests(files, output_dir)

    print("\n[HTAF] Created files:")
    for path in created:
        rel = os.path.relpath(path, output_dir)
        print(f"  {rel}")
    print(f"\n[HTAF] Done. Run with: cd {output_dir} && pytest tests/ -v")
    return created
