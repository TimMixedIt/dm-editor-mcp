from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
import zlib

from dm_editor_mcp import FormatError, ShowFile, Validation
from dm_editor_mcp.compare import compare_shows
from dm_editor_mcp.mbdf import Budget, Container, END_TAG, FILE_TAG, MMS_TAGS
from dm_editor_mcp.showfile import CURRENT, CURRENT_OLD


def fixed(text, width):
    return text.encode("ascii").ljust(width, b"\0")


def parameter(name, width, kind=0, count=1):
    return b"PR " + struct.pack("<BHH", kind, width, count) + fixed(name, 24)


def collection(name, size, count=1, offset=0, parameters=b"", children=b""):
    return (b"COL0" + fixed(name, 24)
            + struct.pack("<5I", len(parameters), len(children), offset, size, count)
            + parameters + children)


def mms(function, schema, values, *, corrupt=False):
    md5 = hashlib.md5(schema, usedforsecurity=False).hexdigest().encode("ascii")
    if corrupt:
        md5 = b"F" * 32
    body = (b"MMSXLIT\0" + fixed(function, 16) + bytes(8) + fixed("V2.00", 12) + md5
            + struct.pack("<III", 0, len(schema), len(values)) + schema + values)
    record = MMS_TAGS[0] + fixed(function, 12) + struct.pack(">III", 0, len(body), 0) + body
    return record + bytes((-len(record)) % 4)


def mbdf(kind, *records, version=b"V\x02\0\0", save_id=b"S" * 16):
    header = (b"#YAMAHA MBDF" + fixed(kind, 12) + struct.pack(">I", 0x24) + bytes(8)
              + fixed("DM7", 16) + version + save_id)
    return header + b"".join(records) + END_TAG + bytes(24)


def file_record(group, name, payload, *, corrupt=False):
    compressed = zlib.compress(payload)
    if corrupt:
        compressed = compressed[:-1] + bytes([compressed[-1] ^ 1])
    prefix = (FILE_TAG + fixed(group, 12)
              + struct.pack(">IIIHHI", len(name) + 8, len(compressed), 0, len(name), 0, 8))
    return (prefix + fixed(name, (len(name) + 3) & ~3) + compressed
            + bytes((-len(compressed)) % 4))


def make_show(*, model="DM7", version=b"V\x02\0\0", old_name="In 1", count=120,
              broken_zlib=False, broken_schema=False, alias=False, tail_byte=False, opaque_value=b"\x01\x04\x00\x80"):
    """Small independent synthetic project with a scene and unmodeled settings."""
    info = collection("Info", 64, parameters=parameter("ProductName", 32) + parameter("ProductSubName", 32))
    project = mms("ProjectInfo", collection("Root", 64, children=info), fixed("DM5" if model.startswith("DM5") else "DM7", 32) + fixed(model, 32))
    label = collection("Label", 72, offset=4, parameters=parameter("Name", 64) + parameter("Color", 8))
    fader = collection("Fader", 2, offset=4 if alias else 76, parameters=parameter("Level", 2, kind=1))
    channels = collection("InputChannel", 78, count=count, children=label + fader)
    mix_schema = collection("Root", 78 * count, children=channels)

    def mixing(first):
        values = bytearray()
        for index in range(count):
            values.extend(bytes([0x37]) * 4)
            values.extend(fixed(first if index == 0 else f"In {index + 1}", 64))
            values.extend(fixed("Red", 8) + struct.pack("<h", -510))
        if tail_byte:
            values[30] = 0xA7
        return mms("Mixing", mix_schema, bytes(values), corrupt=broken_schema)

    opaque = mms("Unknown", collection("Hidden", 4), opaque_value)
    return mbdf(
        "ProjectFile", project,
        file_record("Current", CURRENT, mbdf("Backup", mixing("In 1"), opaque), corrupt=broken_zlib),
        file_record("Current", CURRENT_OLD, mbdf("Backup", mixing(old_name), opaque, save_id=b"O" * 16)),
        file_record("Scn/UserA", "test.dmxs", mbdf("Scene", mixing("Stored"), opaque)),
        version=version,
    )


class ShowFileTests(unittest.TestCase):
    def test_reads_all_input_names_and_validates_every_section(self):
        source = ShowFile.from_bytes(make_show())
        self.assertEqual(source.input_channel_names, tuple(f"In {channel}" for channel in range(1, 121)))
        self.assertEqual(source.model, "DM7")
        self.assertEqual(source.header.version, "V2.00")
        self.assertEqual(source.validation, Validation(4, 3, 7))

    def test_rename_preserves_all_bytes_except_name_slots_and_compression(self):
        original = make_show()
        source = ShowFile.from_bytes(original)
        result = source.rename_input_channel(1, "MCPCH01")
        self.assertEqual(result.input_channel_names, ("MCPCH01",) + source.input_channel_names[1:])
        self.assertEqual(source.to_bytes(), original)

        budget = Budget()
        before, after = Container.parse(original, budget), Container.parse(result.to_bytes(), budget)
        for left, right in zip(before.records, after.records, strict=True):
            if left.name in (CURRENT, CURRENT_OLD):
                previous = before.open_entry(left, budget).data
                expected = previous.replace(fixed("In 1", 64), fixed("MCPCH01", 64), 1)
                self.assertEqual(after.open_entry(right, budget).data, expected)
            else:
                self.assertEqual(before.raw(left), after.raw(right))

    def test_rename_addresses_the_last_channel(self):
        source = ShowFile.from_bytes(make_show())
        result = source.rename_input_channel(120, "LAST120")
        self.assertEqual(result.input_channel_names, source.input_channel_names[:-1] + ("LAST120",))

    def test_rename_preserves_a_library_preset_byte_for_byte(self):
        preset = mbdf("Preset", mms("PresetValues", collection("Hidden", 4), b"\x01\x04\x00\x80"))
        record = file_record("Lib/PEQ", "test.dmxp", preset)
        existing = make_show()
        original = existing[:-36] + record + existing[-36:]
        source = ShowFile.from_bytes(original)
        result = source.rename_input_channel(1, "MCPCH01")
        output = Container.parse(result.to_bytes(), Budget())
        self.assertEqual(result.validation, Validation(5, 4, 8))
        self.assertEqual(output.raw(output.records[-2]), record)

    def test_noop_preserves_byte_identity(self):
        source = ShowFile.from_bytes(make_show())
        self.assertEqual(source.rename_input_channel(1, "In 1").to_bytes(), source.to_bytes())
        self.assertEqual(compare_shows(source, source), ())

    def test_comparison_distinguishes_save_metadata_and_value_changes(self):
        raw = make_show()
        source = ShowFile.from_bytes(raw)
        resaved = ShowFile.from_bytes(raw[:0x38] + bytes(16) + raw[0x48:])
        self.assertEqual([difference.part for difference in compare_shows(source, resaved)], ["save_metadata"])

        renamed = source.rename_input_channel(1, "MCPCH01")
        differences = compare_shows(source, renamed)
        self.assertEqual([part.part for part in differences], ["mms_values", "mms_values"])
        self.assertEqual({(part.first_offset, part.last_offset) for part in differences}, {(4, 10)})

    def test_comparison_reports_unmapped_data_even_if_channel_names_match(self):
        source = ShowFile.from_bytes(make_show())
        other = ShowFile.from_bytes(make_show(opaque_value=b"\x01\x04\x00\x81"))
        self.assertEqual(source.input_channel_names, other.input_channel_names)
        changes = compare_shows(source, other)
        self.assertEqual(len(changes), 3)
        self.assertTrue(all(change.path.endswith(":Unknown") for change in changes))
        self.assertEqual([(change.part, change.first_offset) for change in changes], [("mms_values", 3)] * 3)

    def test_invalid_checksums_and_end_marker_are_rejected(self):
        for value in (make_show(broken_zlib=True), make_show(broken_schema=True), make_show() + b"X"):
            with self.assertRaises(FormatError):
                ShowFile.from_bytes(value)

    def test_renaming_fails_if_old_value_or_layout_is_ambiguous(self):
        for options in ({"alias": True}, {"tail_byte": True}):
            source = ShowFile.from_bytes(make_show(**options))
            with self.subTest(options=options), self.assertRaises(FormatError):
                source.rename_input_channel(1, "MCPCH01")

    def test_renaming_overwrites_a_lagging_old_backup(self):
        # the Editor's .old backup may be one change behind Current, see test_lagging_backup.py
        source = ShowFile.from_bytes(make_show(old_name="Different"))
        renamed = source.rename_input_channel(1, "MCPCH01")
        self.assertEqual([snapshot.names()[0] for snapshot in renamed._current], ["MCPCH01", "MCPCH01"])

    def test_refuses_writing_other_versions(self):
        source = ShowFile.from_bytes(make_show(version=b"V\x01\x05\0"))
        with self.assertRaises(FormatError):
            source.rename_input_channel(1, "MCPCH01")

    def test_writes_a_dm5_as_experimental_within_its_channels(self):
        for model, count in (("DM5", 60), ("DM5C", 48)):
            with self.subTest(model=model):
                source = ShowFile.from_bytes(make_show(model=model))
                self.assertEqual(len(source.input_channel_names), count)
                self.assertEqual({c.status for c in source.capabilities()}, {"experimental"})
                with self.assertRaises(ValueError):
                    source.rename_input_channel(count + 1, "x")

    def test_writes_a_dm7_compact_as_experimental_within_its_72_channels(self):
        source = ShowFile.from_bytes(make_show(model="DM7C"))  # the file keeps all 120 channels
        self.assertEqual(len(source.input_channel_names), 72)
        self.assertEqual(source.rename_input_channel(72, "LAST72").input_channel_names[-1], "LAST72")
        self.assertEqual({c.status for c in source.capabilities()}, {"experimental"})
        with self.assertRaises(ValueError):
            source.rename_input_channel(73, "HIDDEN")

    def test_writes_a_later_minor_version_as_experimental(self):
        source = ShowFile.from_bytes(make_show(version=b"V\x02\x01\0"))
        self.assertEqual(source.rename_input_channel(1, "MCPCH01").input_channel_names[0], "MCPCH01")
        self.assertEqual({c.status for c in source.capabilities()}, {"experimental"})

    def test_validates_name_and_one_based_channel_number(self):
        source = ShowFile.from_bytes(make_show())
        for channel, name in ((0, "x"), (121, "x"), (True, "x"), (1, "ABCDEFGHI"), (1, "Über"), (1, "X\0")):
            with self.subTest(channel=channel, name=name), self.assertRaises(ValueError):
                source.rename_input_channel(channel, name)

    def test_atomic_save_never_overwrites_a_competing_write(self):
        source = ShowFile.from_bytes(make_show())
        edited = source.rename_input_channel(1, "MCPCH01")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "test.dmxf"

            def save(candidate):
                try:
                    candidate.save_as(path)
                    return True
                except FileExistsError:
                    return False

            with ThreadPoolExecutor(max_workers=2) as executor:
                self.assertEqual(sum(executor.map(save, (source, edited))), 1)
            self.assertIn(ShowFile.open(path).to_bytes(), (source.to_bytes(), edited.to_bytes()))
            self.assertEqual(list(path.parent.iterdir()), [path])
