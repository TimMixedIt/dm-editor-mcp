"""Read, validate, and stage edits to local DM7 shows."""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Iterable
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Iterator

from . import models
from .channel import (
    Capability, InputDifference, InputEdit, InputParameter, InputSource, InputValue, LEGACY_AES,
    PortKind, decode_input, encode_input, input_capabilities, locate_input, read_stereo_pair,
)
from .mbdf import Budget, Container, FILE_TAG, FormatError, HEADER_SIZE, Header, MAX_PROJECT_SIZE, MMS_TAGS, Record, Section

if TYPE_CHECKING:
    from .fields import FieldDifference


CURRENT = "CurrentBackupFile.bup"
CURRENT_OLD = "CurrentBackupFile.bup.old"
CHANNEL_PATH = "InputChannel"
NAME_WIDTH = 64


@dataclass(frozen=True, slots=True)
class Validation:
    containers: int
    compressed_entries: int
    schema_checksums: int


@dataclass(frozen=True, slots=True)
class _Current:
    record: Record
    contents: Container
    mixing: Section

    def name_slice(self, index: int, *, disjoint: bool = False) -> slice:
        path = ((CHANNEL_PATH, index), ("Label", 0))
        return self.mixing.text_slice(path, "Name", NAME_WIDTH, disjoint=disjoint)

    def names(self) -> tuple[str, ...]:
        count = self.mixing.root.child(CHANNEL_PATH).count
        if not 1 <= count <= 120:
            raise FormatError(f"Unsupported DM7 input count: {count}")
        return tuple(_text(self.contents.data[self.name_slice(index)]) for index in range(count))


@dataclass(frozen=True, slots=True)
class ShowFile:
    """A decoded, immutable snapshot. All input-channel numbers are one-based."""

    header: Header
    model: str
    input_channel_names: tuple[str, ...]
    validation: Validation
    _outer: Container
    _current: tuple[_Current, ...]

    @classmethod
    def open(cls, source: str | os.PathLike[str]) -> ShowFile:
        path = Path(source)
        if not path.is_file():
            raise FormatError(f"Not a regular show file: {path}")
        with path.open("rb") as file:
            data = file.read(MAX_PROJECT_SIZE + 1)
        return cls.from_bytes(data)

    @classmethod
    def from_bytes(cls, data: bytes) -> ShowFile:
        budget = Budget()
        outer = Container.parse(bytes(data), budget)
        if outer.header.kind != "ProjectFile" or outer.header.model != "DM7":
            raise FormatError("Expected a DM7-family MBDF ProjectFile")

        current: dict[str, _Current] = {}
        project: Section | None = None
        entry_count = section_count = 0
        for container, section, entry, nested in _walk(outer, budget):
            if section is not None:
                section_count += 1
                if container is outer and section.function == "ProjectInfo":
                    if project is not None:
                        raise FormatError("ProjectInfo is ambiguous")
                    project = section
            if entry is not None and nested is not None:
                entry_count += 1
                if container is outer and entry.group == "Current" and entry.name in (CURRENT, CURRENT_OLD):
                    if entry.name in current or nested.header.kind != "Backup":
                        raise FormatError(f"Unexpected or duplicate current entry: {entry.name}")
                    mixing = _one_section(nested, budget, "Mixing")
                    current[entry.name] = _Current(entry, nested, mixing)

        if CURRENT not in current or project is None:
            raise FormatError("ProjectInfo or the current mixing backup is missing")
        model = _text(outer.data[project.text_slice((("Info", 0),), "ProductSubName", 32)])
        family = _text(outer.data[project.text_slice((("Info", 0),), "ProductName", 32)])
        if model not in models.MODELS or family != models.LIMITS[model].family:
            raise FormatError(f"Unsupported product model: {family}/{model}")
        names = current[CURRENT].names()[:models.LIMITS[model].inputs]  # smaller models also store the hidden channels
        snapshots = tuple(current[name] for name in (CURRENT, CURRENT_OLD) if name in current)
        if CURRENT_OLD in current and len(current[CURRENT_OLD].names()) != len(current[CURRENT].names()):
            raise FormatError("The current and previous backups have different input counts")
        return cls(outer.header, model, names, Validation(entry_count + 1, entry_count, section_count), outer, snapshots)

    def to_bytes(self) -> bytes:
        return self._outer.data

    def rename_input_channel(self, channel: int, name: str) -> ShowFile:
        """Compatibility entry point for changing a single name."""
        return self.edit_inputs((InputEdit(channel, InputParameter.NAME, name),))

    def capabilities(self) -> tuple[Capability, ...]:
        return input_capabilities(self.model, self.header.version, self.header.version_bytes)

    def _index(self, channel: int) -> int:
        if type(channel) is not int or not 1 <= channel <= len(self.input_channel_names):
            raise ValueError(f"Input channel must be between 1 and {len(self.input_channel_names)}")
        return channel - 1

    def _require_parameter(self, parameter: InputParameter, *, writing: bool = False) -> None:
        if not isinstance(parameter, InputParameter):
            raise TypeError("Expected an InputParameter")
        capability = next(item for item in self.capabilities() if item.parameter is parameter)
        if not (capability.write if writing else capability.read):
            action = "Editing" if writing else "Reading"
            raise FormatError(f"{action} {parameter} is unsupported on {self.model} {self.header.version}")

    def input_value(self, channel: int, parameter: InputParameter) -> InputValue:
        index = self._index(channel)
        self._require_parameter(parameter)
        snapshot = self._current[0]
        data = snapshot.contents.data
        if parameter is InputParameter.STEREO_PAIR:
            return read_stereo_pair(snapshot.mixing, data, index, len(self.input_channel_names))
        return decode_input(parameter, locate_input(snapshot.mixing, data, index, parameter).read(data))

    def edit_stereo_pair(self, source: int, target: int, *,
                         paired: bool = True) -> tuple[ShowFile, tuple[FieldDifference, ...]]:
        """Stage Make Pair from source to target, or Break Pair with paired=False."""
        from .stereo import stage_pair

        return stage_pair(self, source, target, make=paired)

    def preview_input_edits(self, edits: Iterable[InputEdit]) -> tuple[InputDifference, ...]:
        """Validate the entire batch and return semantic changes without writing a file."""
        differences, _ = self._plan_input_edits(edits)
        return differences

    def edit_inputs(self, edits: Iterable[InputEdit]) -> ShowFile:
        """Stage a batch as a separate snapshot. Publishing it requires save_as()."""
        differences, replacements = self._plan_input_edits(edits)
        if not differences:
            return self
        entries = {record: bytes(data) for record, data in replacements.items()}
        result = ShowFile.from_bytes(self._outer.replace_entries(entries))
        self._verify_replacement(result, entries)
        names = list(self.input_channel_names)
        for change in differences:
            if result.input_value(change.channel, change.parameter) != change.after:
                raise FormatError(f"Re-read did not verify CH {change.channel} {change.parameter}")
            if change.parameter is InputParameter.NAME:
                names[change.channel - 1] = str(change.after)
        if result.input_channel_names != tuple(names):
            raise FormatError("Unexpected change to input channel names")
        return result

    def _plan_input_edits(self, edits: Iterable[InputEdit]) -> tuple[tuple[InputDifference, ...], dict[Record, bytearray]]:
        differences: list[InputDifference] = []
        replacements: dict[Record, bytearray] = {}
        targets: set[tuple[int, InputParameter]] = set()
        for edit in edits:
            if not isinstance(edit, InputEdit):
                raise TypeError("Expected an InputEdit")
            index = self._index(edit.channel)
            self._require_parameter(edit.parameter, writing=True)
            key = (edit.channel, edit.parameter)
            if key in targets:
                raise ValueError(f"Repeated setting {edit.parameter} for input {edit.channel}")
            targets.add(key)
            new = encode_input(edit.parameter, edit.value)
            if edit.parameter in (InputParameter.PATCH, InputParameter.PATCH_B):
                source = decode_input(edit.parameter, new)
                if source.port is not None:
                    models.check_source(self.model, source.kind.value, source.port)
            before = self.input_value(edit.channel, edit.parameter)
            after = decode_input(edit.parameter, new)
            if before == after:
                continue
            if edit.parameter in (InputParameter.PATCH, InputParameter.PATCH_B) and (
                not isinstance(before, InputSource)
                or (before.kind is PortKind.UNKNOWN and before.raw not in LEGACY_AES)
            ):
                raise FormatError("The current input source has an unknown code; it is left as it is")
            # `before` comes from Current; the .old backup may be one change behind and gets the new value too
            for snapshot in self._current:
                original = snapshot.contents.data
                location = locate_input(snapshot.mixing, original, index, edit.parameter, writing=True)
                if snapshot.record not in replacements:
                    replacements[snapshot.record] = bytearray(original)
                location.write(replacements[snapshot.record], new)
            differences.append(InputDifference(edit.channel, edit.parameter, before, after))

        return tuple(differences), replacements

    def _verify_replacement(self, result: ShowFile, entries: dict[Record, bytes]) -> None:
        before, after = self._outer, result._outer
        if before.data[:HEADER_SIZE] != after.data[:HEADER_SIZE] or len(before.records) != len(after.records):
            raise FormatError("The project header or record count changed unexpectedly")
        post_edit = {record: after.open_entry(record, Budget()).data for record in after.records if record.tag == FILE_TAG}
        for original, new in zip(before.records, after.records, strict=True):
            if original in entries:
                original_prefix = before.data[original.start:original.body_start]
                result_prefix = after.data[new.start:new.body_start]
                if (original_prefix[:28] != result_prefix[:28] or original_prefix[32:] != result_prefix[32:]
                        or post_edit.get(new) != entries[original]):
                    raise FormatError(f"Unexpected changes to file record {original.name}")
            elif before.raw(original) != after.raw(new):
                raise FormatError(f"Unexpected changes to untouched record {original.name or original.tag!r}")

    def _insert_entry(self, index: int, group: str, name: str, payload: bytes) -> ShowFile:
        """Add one file entry in front of outer record `index` and check that nothing else moved or changed."""
        before = self._outer
        result = ShowFile.from_bytes(before.insert_entry(index, group, name, payload))
        after = result._outer
        rest = list(after.records)
        new = rest.pop(index)
        if ((new.group, new.name) != (group, name) or after.open_entry(new, Budget()).data != payload
                or before.data[:HEADER_SIZE] != after.data[:HEADER_SIZE]
                or [before.raw(r) for r in before.records] != [after.raw(r) for r in rest]):
            raise FormatError(f"Unexpected changes while adding {group}/{name}")
        return result

    def _remove_entry(self, index: int) -> ShowFile:
        """Drop one file entry and check that nothing else moved or changed."""
        before = self._outer
        result = ShowFile.from_bytes(before.remove_entry(index))
        kept = [before.raw(r) for i, r in enumerate(before.records) if i != index]
        if (before.data[:HEADER_SIZE] != result._outer.data[:HEADER_SIZE]
                or kept != [result._outer.raw(r) for r in result._outer.records]):
            raise FormatError("Unexpected changes while removing a file entry")
        return result

    def save_as(self, destination: str | os.PathLike[str]) -> Path:
        """Publish a complete file atomically and fail if the destination exists."""
        target = Path(destination)
        temporary: Path | None = None
        try:
            with NamedTemporaryFile(dir=target.parent, prefix=f".{target.name}.", delete=False) as file:
                temporary = Path(file.name)
                file.write(self.to_bytes())
                file.flush()
                os.fsync(file.fileno())
            os.link(temporary, target)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return target


def _text(raw: bytes) -> str:
    try:
        return raw.split(b"\0", 1)[0].decode("utf-8")
    except UnicodeDecodeError as error:
        raise FormatError("Invalid UTF-8 in an MMSXLIT text field") from error


def _one_section(container: Container, budget: Budget, name: str) -> Section:
    matches = [Section.parse(container, record, budget) for record in container.records
               if record.tag in MMS_TAGS and container.data[record.body_start + 8:record.body_start + 24]
               .split(b"\0", 1)[0] == name.encode("ascii")]
    if len(matches) != 1:
        raise FormatError(f"Missing or ambiguous {name} section")
    return matches[0]


def _walk(container: Container, budget: Budget, depth: int = 0
          ) -> Iterator[tuple[Container, Section | None, Record | None, Container | None]]:
    for record in container.records:
        if record.tag in MMS_TAGS:
            yield container, Section.parse(container, record, budget), None, None
        elif record.tag == FILE_TAG:
            if depth >= 3:
                raise FormatError("Too many nested layers in the MBDF project")
            nested = container.open_entry(record, budget)
            yield container, None, record, nested
            yield from _walk(nested, budget, depth + 1)
