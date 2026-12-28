"""Inspect an MBDF project header without interpreting or editing its payload."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

from .mbdf import HEADER_SIZE, MAGIC


# Header layout: show-file-skills, Yamaha format notes, section 4.1.
# https://github.com/michaelkeithlewis/show-file-skills/blob/597833c7d341fa909c75e3e30563063a4ffc2d63/yamaha/references/FORMAT.md#41-header-bb-g2-walk
PROJECT_KIND = b"ProjectFile\x00"


def inspect_project(path: Path) -> dict[str, str | int | None]:
    """Return header observations and a byte fingerprint of a local project."""
    if not path.is_file():
        raise ValueError("Pfad ist keine lesbare reguläre Datei.")

    with path.open("rb") as source:
        header = source.read(HEADER_SIZE)
        if len(header) != HEADER_SIZE or not header.startswith(MAGIC):
            raise ValueError("Kein vollständiger Yamaha-MBDF-Header.")
        if header[0x0C:0x18] != PROJECT_KIND:
            raise ValueError("Erwartet wird ein MBDF-Projekt (ProjectFile).")

        model = header[0x24:0x34].split(b"\0", 1)[0].decode("ascii")
        if not model or not model.isprintable():
            raise ValueError("Ungültiger Modelltext im Header.")

        tag, major, minor, reserved = header[0x34:0x38]
        version = f"V{major}.{minor:02d}" if tag == ord("V") and reserved == 0 else None
        fingerprint = hashlib.sha256(header)
        size = len(header)
        while chunk := source.read(1024 * 1024):
            fingerprint.update(chunk)
            size += len(chunk)

    return {
        "container": "Yamaha MBDF",
        "kind": "ProjectFile",
        "header_model": model,
        "header_version": version,
        "header_version_hex": header[0x34:0x38].hex(" "),
        "size_bytes": size,
        "sha256": fingerprint.hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Header einer lokalen Yamaha-Testshow lesen.")
    parser.add_argument("file", type=Path, help="Pfad zu einer eigens erstellten Testshow")
    args = parser.parse_args()
    try:
        result = inspect_project(args.file)
    except (OSError, ValueError) as error:
        print(f"Dateiprüfung fehlgeschlagen: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
