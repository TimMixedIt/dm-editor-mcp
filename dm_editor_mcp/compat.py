"""Version check for showfiles that are newer than the reference DMXF V2.00 / DM Editor 2.0.0.

V2.02 (DM Editor 2.0.2) is tested too and counts like V2.00.

Every MMSXLIT section carries its own schema. Comparing the schema checksums of an opened file with those of the
reference series shows whether a newer Editor changed any layout. It cannot show a changed meaning of a value, so
a newer file is never reported as "confirmed".

Usage: python -m dm_editor_mcp.compat show.dmxf
       python -m dm_editor_mcp.compat --write-reference reference1.dmxf reference2.dmxf ...
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from . import models
from .channel import DM7_V200, TESTED_VERSIONS
from .mbdf import Budget
from .showfile import ShowFile, _walk

REFERENCE_FILE = Path(__file__).with_name("reference_schemas.json")


def is_newer(version_bytes: bytes) -> bool:
    """A later minor version of the reference major version, e.g. V2.01."""
    tag, major, minor, reserved = version_bytes
    return tag == ord("V") and reserved == 0 and major == DM7_V200[1] and minor > DM7_V200[2]


def schemas(show: ShowFile) -> dict[str, set[str]]:
    """Section name -> schema checksums found anywhere in the file."""
    found: dict[str, set[str]] = {}
    for _container, section, _entry, _nested in _walk(show._outer, Budget()):
        if section is not None:
            found.setdefault(section.function, set()).add(section.schema_md5)
    return found


def check(show: ShowFile) -> dict[str, Any]:
    reference = json.loads(REFERENCE_FILE.read_text(encoding="utf-8"))
    found = schemas(show)
    changed = sorted(name for name, sums in found.items() if name in reference and sums - set(reference[name]))
    unknown = sorted(set(found) - set(reference))
    result: dict[str, Any] = {"format_version": show.header.version,
                              "tested_version": show.header.version_bytes in TESTED_VERSIONS,
                              "changed_layouts": changed, "unknown_sections": unknown}
    if not result["tested_version"]:
        layout = ("Section layouts differ from V2.00 in: " + ", ".join(changed + unknown) + "."
                  if changed or unknown else "All section layouts match V2.00.")
        result["warning"] = (f"This file is {show.header.version}, not a tested version (V2.00, V2.02). {layout} "
                             "Changes are reported as experimental. Check the saved copy in DM Editor before using it.")
    elif show.model != "DM7":
        result["warning"] = (f"{models.LIMITS[show.model].name} support is experimental: it has {models.LIMITS[show.model].inputs} input "
                             "channels and fewer ports than a DM7. Check the saved copy in DM Editor before using it.")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare a showfile's section layouts with the V2.00 reference.")
    parser.add_argument("--write-reference", action="store_true", help="rebuild the reference from V2.00 files")
    parser.add_argument("files", nargs="+")
    arguments = parser.parse_args()
    if not arguments.write_reference:
        for name in arguments.files:
            print(json.dumps({"file": name, **check(ShowFile.open(name))}, indent=2))
        return
    reference: dict[str, set[str]] = {}
    for name in arguments.files:
        show = ShowFile.open(name)
        if show.header.version_bytes != DM7_V200:
            parser.error(f"{name} is {show.header.version}, the reference must be V2.00")
        for section, sums in schemas(show).items():
            reference.setdefault(section, set()).update(sums)
    text = json.dumps({key: sorted(reference[key]) for key in sorted(reference)}, indent=1)
    REFERENCE_FILE.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
