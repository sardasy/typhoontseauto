# generator/exporter.py — writes generated test files to disk
import os
from typing import Dict


def write_tests(files: Dict[str, str], output_dir: str) -> list:
    """
    Write generated file contents to output_dir.

    Args:
        files: dict of relative_path -> content
        output_dir: root directory for output (e.g. HTAF/tests/)

    Returns:
        list of absolute paths created
    """
    created = []
    for rel_path, content in files.items():
        abs_path = os.path.join(output_dir, rel_path)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        with open(abs_path, "w", encoding="utf-8") as f:
            f.write(content)
        created.append(abs_path)
    return created
