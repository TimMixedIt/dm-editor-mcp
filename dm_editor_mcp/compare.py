"""Compare MBDF structure and payloads while retaining save metadata as evidence."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import zip_longest

from .mbdf import Budget, Container, FILE_TAG, MMS_TAGS, Record, Section
from .showfile import ShowFile


@dataclass(frozen=True, slots=True)
class Difference:
    path: str
    part: str
    before_size: int
    after_size: int
    differing_bytes: int
    first_offset: int | None
    last_offset: int | None


def compare_shows(before: ShowFile, after: ShowFile) -> tuple[Difference, ...]:
    """Return differences in component-relative byte offsets, including unknown values."""
    budgets = Budget(), Budget()
    left = Container.parse(before.to_bytes(), budgets[0])
    right = Container.parse(after.to_bytes(), budgets[1])
    differences: list[Difference] = []
    _compare_containers(left, right, "/", budgets, differences)
    return tuple(differences)


def _record_key(record: Record) -> tuple[bytes, str, str]:
    return record.tag, record.group, record.name


def _compare_containers(before: Container, after: Container, path: str, budgets: tuple[Budget, Budget],
                        differences: list[Difference]) -> None:
    parts = (("header", slice(0, 0x38)), ("save_metadata", slice(0x38, 0x48)))
    for label, region in parts:
        _difference(path, label, before.data[region], after.data[region], differences)

    for index, (left, right) in enumerate(zip_longest(before.records, after.records), 1):
        if left is None or right is None or _record_key(left) != _record_key(right):
            old = before.raw(left) if left is not None else b""
            new = after.raw(right) if right is not None else b""
            _difference(f"{path}{index}", "record_identity_or_order", old, new, differences)
            continue
        if before.raw(left) == after.raw(right):
            continue
        name = f"{left.group}/{left.name}" if left.group else left.name
        label = f"{path}{index}:{name or left.tag.rstrip(bytes(1)).decode('ascii')}"
        if left.tag == FILE_TAG:
            _compare_file_record(before, after, left, right, label, budgets, differences)
        elif left.tag in MMS_TAGS:
            lb = Section.parse(before, left, budgets[0]).data_start
            rb = Section.parse(after, right, budgets[1]).data_start
            _difference(label, "mms_schema_and_prefix", before.data[left.start:lb], after.data[right.start:rb],
                        differences)
            _difference(label, "mms_values", before.data[lb:left.body_start + left.body_size],
                        after.data[rb:right.body_start + right.body_size], differences)
            _difference(label, "record_padding", before.data[left.body_start + left.body_size:left.end],
                        after.data[right.body_start + right.body_size:right.end], differences)
        else:
            _difference(label, "record", before.raw(left), after.raw(right), differences)


def _compare_file_record(before: Container, after: Container, left: Record, right: Record, label: str,
                         budgets: tuple[Budget, Budget], differences: list[Difference]) -> None:
    a = before.data[left.start:left.body_start]
    b = after.data[right.start:right.body_start]
    _difference(label, "file_prefix", a[:28] + a[32:], b[:28] + b[32:], differences)
    inner_a, inner_b = before.open_entry(left, budgets[0]), after.open_entry(right, budgets[1])
    if inner_a.data == inner_b.data:
        _difference(label, "compression_only", before.data[left.body_start:left.end],
                    after.data[right.body_start:right.end], differences)
    else:
        _compare_containers(inner_a, inner_b, f"{label}/", budgets, differences)


def _difference(path: str, part: str, before: bytes, after: bytes, output: list[Difference]) -> None:
    if before == after:
        return
    count = 0
    first = last = None
    for offset, (left, right) in enumerate(zip_longest(before, after)):
        if left != right:
            count += 1
            if first is None:
                first = offset
            last = offset
    output.append(Difference(path, part, len(before), len(after), count, first, last))
