#!/usr/bin/env python3

from __future__ import annotations

import json
import unittest
import struct
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

import build_windows_v1008
from build_android_v1008 import merge_asset, resplit_asset, sha256, verify_inputs as verify_android_inputs
from build_mac_v1006_port import EXPECTED_FILES, verify_inputs
from capture_pc_source_manifest import create_manifest
from patch_pc_textassets import BACKERS_LOCAL_VERSION, Table, load_overrides, port_mono_payload, translate_table
from patch_pc_scene_static_text import current_m_text, game_object_path_id
from patch_pc_header_alignment import TMP_TYPE_HASH, alignment_field, header_reader
from patch_party_layout import horizontal_bounds, tmp_alignment_offsets
from rebuild_pretendard_tmp_font import (
    ANDROID_HANGUL_GLYPH_GAP,
    ANDROID_PADDING,
    ANDROID_POINT_SIZE,
    FONT_PATH,
    HANGUL_GLYPH_GAP,
    PADDING,
    POINT_SIZE,
    match_glyph_templates,
    pack_rectangles,
    render_android_glyph,
    render_glyph,
    required_characters,
)


class RawReader:
    def __init__(self, raw: bytes):
        self.raw = raw

    def get_raw_data(self) -> bytes:
        return self.raw


class TranslationPortTest(unittest.TestCase):
    def test_desktop_manifest_rejects_cross_platform_build(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "windows source manifest"):
            verify_inputs(Path("missing.zip"), Path("missing-data"), {"platform": "macos"}, platform="windows")

    def test_clean_desktop_manifest_records_platform_and_all_assets(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            data = root / "YourChronicle_Data"
            data.mkdir()
            for index, name in enumerate(EXPECTED_FILES):
                (data / name).write_bytes(bytes([index]))
            release = root / "v1.006.zip"
            release.write_bytes(b"translation donor")
            manifest = create_manifest("windows", "2.7.14", data, release)
            self.assertEqual(manifest["platform"], "windows")
            self.assertEqual(manifest["game_version"], "2.7.14")
            self.assertEqual(set(manifest["clean_files"]), set(EXPECTED_FILES))

    def test_windows_build_uses_selected_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            manifest = root / "manifest.json"
            overrides = root / "overrides.csv"
            manifest.write_text("{}", encoding="utf-8")
            overrides.write_text("", encoding="utf-8")
            with (
                patch.object(build_windows_v1008, "make_windows_font_node", return_value="node"),
                patch.object(build_windows_v1008, "build_desktop", return_value={"ok": True}) as desktop,
            ):
                result = build_windows_v1008.build(
                    root / "release.zip", root / "data", root / "output", manifest, overrides
                )

            self.assertEqual(result, {"ok": True})
            self.assertEqual(desktop.call_args.kwargs["overrides_path"], overrides)

    def test_android_build_uses_selected_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            base = root / "base.apk"
            abi = root / "split.apk"
            release = root / "release.zip"
            for path, content in ((base, b"base"), (abi, b"abi"), (release, b"release")):
                path.write_bytes(content)
            manifest = root / "manifest.json"
            manifest.write_text(
                json.dumps({
                    "platform": "android",
                    "game_version": "2.7.15",
                    "apk_sha256": {"base.apk": sha256(base), "split_config.arm64_v8a.apk": sha256(abi)},
                    "v1.006_zip_sha256": sha256(release),
                }),
                encoding="utf-8",
            )

            self.assertEqual(
                verify_android_inputs(base, abi, release, manifest)["game_version"],
                "2.7.15",
            )

    def test_android_split_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            original = bytes(range(256)) * 9000
            (root / "level1").write_bytes(original)
            self.assertEqual(resplit_asset(root, "level1"), 3)
            self.assertEqual(merge_asset(root, "level1"), 3)
            self.assertEqual((root / "level1").read_bytes(), original)

    def test_android_split_can_keep_known_good_merged_asset(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            original = bytes(range(256)) * 9000
            (root / "sharedassets1.assets").write_bytes(original)
            self.assertEqual(
                resplit_asset(root, "sharedassets1.assets", keep_merged=True),
                3,
            )
            self.assertEqual((root / "sharedassets1.assets").read_bytes(), original)

    def test_pretendard_atlas_packing_wraps_without_overlap(self) -> None:
        self.assertEqual(pack_rectangles([(4, 3), (4, 2), (3, 4)], 8, 10), [(0, 0), (0, 4), (5, 4)])

    def test_pretendard_normalizes_metrics_without_resizing_glyph(self) -> None:
        font = ImageFont.truetype(str(FONT_PATH), POINT_SIZE)
        character = "격"
        left, top, right, bottom = font.getbbox(character, anchor="ls")
        source = Image.new("L", (right - left, bottom - top), 0)
        ImageDraw.Draw(source).text(
            (-left, -top), character, font=font, fill=255, anchor="ls"
        )
        ink_box = source.getbbox()
        self.assertIsNotNone(ink_box)
        sdf, metrics = render_glyph(font, character)
        self.assertEqual(metrics["m_Width"], ink_box[2] - ink_box[0])
        self.assertEqual(metrics["m_Height"], ink_box[3] - ink_box[1])
        self.assertEqual(metrics["m_HorizontalBearingX"], HANGUL_GLYPH_GAP / 2)
        self.assertEqual(metrics["m_HorizontalBearingY"], -(top + ink_box[1]))
        self.assertEqual(
            metrics["m_HorizontalAdvance"],
            metrics["m_Width"] + HANGUL_GLYPH_GAP,
        )
        self.assertEqual(
            metrics["m_HorizontalAdvance"] - metrics["m_Width"],
            HANGUL_GLYPH_GAP,
        )
        self.assertEqual(
            sdf.size,
            (
                metrics["m_Width"] + PADDING * 2,
                metrics["m_Height"] + PADDING * 2,
            ),
        )

    def test_android_font_reuses_smallest_fitting_native_cells(self) -> None:
        templates = [
            {"m_Index": 1, "m_GlyphRect": {"m_Width": 39, "m_Height": 40}},
            {"m_Index": 2, "m_GlyphRect": {"m_Width": 40, "m_Height": 41}},
        ]
        matched = match_glyph_templates([(39, 41), (39, 40)], templates)
        self.assertEqual([template["m_Index"] for template in matched], [2, 1])

    def test_android_hangul_uses_scaled_desktop_optical_spacing(self) -> None:
        font = ImageFont.truetype(str(FONT_PATH), ANDROID_POINT_SIZE)
        character = "격"
        left, top, right, bottom = font.getbbox(character, anchor="ls")
        source = Image.new("L", (right - left, bottom - top), 0)
        ImageDraw.Draw(source).text(
            (-left, -top), character, font=font, fill=255, anchor="ls"
        )
        ink_box = source.getbbox()
        self.assertIsNotNone(ink_box)
        sdf, metrics = render_android_glyph(font, character)
        self.assertEqual(metrics["m_Width"], ink_box[2] - ink_box[0])
        self.assertEqual(metrics["m_Height"], ink_box[3] - ink_box[1])
        self.assertEqual(metrics["m_HorizontalBearingX"], ANDROID_HANGUL_GLYPH_GAP / 2)
        self.assertAlmostEqual(
            metrics["m_HorizontalAdvance"] - metrics["m_Width"],
            ANDROID_HANGUL_GLYPH_GAP,
        )
        self.assertEqual(
            sdf.size,
            (
                metrics["m_Width"] + ANDROID_PADDING * 2,
                metrics["m_Height"] + ANDROID_PADDING * 2,
            ),
        )

    def test_pretendard_character_source_excludes_corrected_typo_glyphs(self) -> None:
        characters = required_characters()
        self.assertNotIn("댊", characters)
        self.assertNotIn("봼", characters)

    def test_pretendard_character_source_uses_selected_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            overrides = Path(value) / "overrides.csv"
            overrides.write_text("asset,id,field,ko,match_en\nTest,key,name,춥다,\n", encoding="utf-8")

            self.assertIn("춥", required_characters(overrides))

    def test_current_update_override_keys_are_present(self) -> None:
        overrides = load_overrides(Path("work/translation/mac_2.7.16_overrides.csv"))
        expected = {
            ("YC_HelpSection", "instant", "Explanation", ""),
            ("YC_HelpSection", "loop", "Explanation", ""),
            ("YC_HelpSection", "dungeon", "Explanation", ""),
            ("YC_HelpSection", "sloth_action", "Explanation", ""),
            ("[Translation]Option_OptionName", "enableUIForSmallScreen", "name", "TouchScreenLayout"),
            ("[Translation]Option_OptionName", "enableUIForSmallScreen", "description", "Alayoutfortouchscreens."),
            ("[Translation]Other_Name", "eatAllConfirmationWindow", "name", "Areyousureyouwantto\"EatAll\"?"),
            ("[Translation]Sentence_All", "MobileMode_ConfirmToEnable", "name", "YouarecurrentlyusingthePClayout.Wouldyouliketochangetothetouchscreenlayout?"),
            ("[Translation]Sentence_All", "MobileMode_ConfirmToDisable", "name", "Youarecurrentlyusingthetouchscreenlayout.WouldyouliketochangetothePClayout?"),
            ("[Translation]Tutorial_Name", "introduction_end", "name", "Thisistheendofthetutorial!Ifyouneedmoreinformation,youcanlookinthefollowingplaces:1.Hoverthemouseovereverythingyouseeandlookforthetooltipsthatappear.2.Clickthe[?]buttonnextto\"MainMenu\"inthetopleftofthescreentoopenthefullHelpsection.3.Hoveroverthe[Tips]buttonthatsometimesappearsinthetoprightofthescreenorclickittoopenthefullHelpsection.4.Clickoneoftheexternalresourcesonthe\"Other\"tab."),
            ("backers", "Aureliaa", "UpgradeDescription", ""),
            ("backers", "korneel", "UpgradeName", ""),
            ("backers", "korneel", "UpgradeDescription", ""),
            ("yc_version_list", "2.7.16", "name", ""),
        }
        self.assertTrue(expected <= set(overrides))

    def test_party_rect_bounds_cover_pc_and_mobile_anchor_styles(self) -> None:
        self.assertEqual(horizontal_bounds(0, 610, 38, -328, 0, 1, 0.5), (202, 282))
        self.assertEqual(horizontal_bounds(0, 610, -126, 282, 1, 1, 1), (202, 282))

    def test_party_tmp_alignment_offsets_follow_text_length(self) -> None:
        raw = bytearray(352)
        struct.pack_into("<I", raw, 88, 13)
        self.assertEqual(tmp_alignment_offsets(raw), (328, 332, 336))

    def test_current_tmp_alignment_field_is_read(self) -> None:
        raw = bytearray(320)
        struct.pack_into("<I", raw, 88, 4)
        struct.pack_into("<i", raw, 316, 1)
        self.assertEqual(alignment_field(RawReader(bytes(raw))), (316, 1))

    def test_header_reader_uses_tmp_type_among_components(self) -> None:
        wrong = SimpleNamespace(type=SimpleNamespace(name="MonoBehaviour"), serialized_type=SimpleNamespace(old_type_hash=b"wrong"))
        expected = SimpleNamespace(type=SimpleNamespace(name="MonoBehaviour"), serialized_type=SimpleNamespace(old_type_hash=TMP_TYPE_HASH))
        graph = SimpleNamespace(
            root=lambda name: 1,
            child=lambda parent, name: 2,
            game_objects={2: SimpleNamespace(m_Component=[SimpleNamespace(component=SimpleNamespace(path_id=10)), SimpleNamespace(component=SimpleNamespace(path_id=11))])},
            objects={10: wrong, 11: expected},
        )

        self.assertIs(header_reader(graph, 2), expected)

    def test_font_port_preserves_current_monobehaviour_header(self) -> None:
        source = b"S" * 28 + b"font payload"
        target = b"T" * 28 + b"old payload"
        self.assertEqual(port_mono_payload(source, target), b"T" * 28 + b"font payload")

    def test_tmp_text_and_game_object_are_read_from_current_payload(self) -> None:
        raw = bytearray(100)
        struct.pack_into("<q", raw, 4, 567)
        struct.pack_into("<I", raw, 88, 4)
        raw[92:96] = b"PDEF"
        reader = RawReader(bytes(raw))
        self.assertEqual(current_m_text(reader), "PDEF")
        self.assertEqual(game_object_path_id(reader), 567)

    def test_reordered_duplicate_rows_and_current_addition(self) -> None:
        headers = ["id", "US name", "JP name", "CN name"]
        source = Table(
            "[Translation]Test",
            [headers, ["same", "First", "一", "첫째"], ["same", "Second", "二", "둘째"]],
            None,
            None,
        )
        target = Table(
            "[Translation]Test",
            [headers, ["same", "Second", "二", "中文2"], ["new", "New", "新", "新增"], ["same", "First", "一", "中文1"]],
            None,
            None,
        )
        overrides = {("[Translation]Test", "new", "name"): "신규"}
        used: set[tuple[str, str, str]] = set()

        changed, new_rows = translate_table(source, target, overrides, used)

        self.assertEqual((changed, new_rows), (3, 1))
        self.assertEqual([row[3] for row in target.rows[1:]], ["둘째", "신규", "첫째"])
        self.assertEqual(used, set(overrides))

    def test_context_override_changes_only_the_matching_duplicate_row(self) -> None:
        headers = ["id", "US description", "JP description", "CN description"]
        source = Table(
            "[Translation]Test",
            [headers, ["same", "First line", "一", "첫째"], ["same", "Second line", "二", "오타"]],
            None,
            None,
        )
        target = Table(
            "[Translation]Test",
            [headers, ["same", "First line", "一", "中文1"], ["same", "Second line", "二", "中文2"]],
            None,
            None,
        )
        overrides = {("[Translation]Test", "same", "description", "Secondline"): "둘째"}
        changed, new_rows = translate_table(source, target, overrides, set())

        self.assertEqual((changed, new_rows), (2, 0))
        self.assertEqual([row[3] for row in target.rows[1:]], ["첫째", "둘째"])

    def test_changed_source_requires_review(self) -> None:
        headers = ["id", "US name", "JP name", "CN name"]
        source = Table("[Translation]Test", [headers, ["key", "Old", "旧", "이전"]], None, None)
        target = Table("[Translation]Test", [headers, ["key", "Changed", "変更", "中文"]], None, None)
        with self.assertRaisesRegex(RuntimeError, "changed source text needs review"):
            translate_table(source, target, {}, set())

    def test_new_table_requires_explicit_translation_for_every_field(self) -> None:
        headers = [
            "id",
            "US name",
            "JP name",
            "CN name",
            "US description",
            "JP description",
            "CN description",
        ]
        target = Table(
            "[Translation]New",
            [headers, ["key", "New", "新", "新增", "Description", "説明", "描述"]],
            None,
            None,
        )
        overrides = {
            ("[Translation]New", "key", "name"): "신규",
            ("[Translation]New", "key", "description"): "설명",
        }
        used: set[tuple[str, str, str]] = set()

        changed, new_rows = translate_table(None, target, overrides, used)

        self.assertEqual((changed, new_rows), (2, 1))
        self.assertEqual(target.rows[1][3::3], ["신규", "설명"])
        self.assertEqual(used, set(overrides))

        with self.assertRaisesRegex(RuntimeError, "untranslated current row"):
            translate_table(None, target, {}, set())

    def test_backers_translation_cannot_be_replaced_by_server_revision(self) -> None:
        headers = [
            "24",
            "id",
            "US UpgradeName",
            "JP UpgradeName",
            "CN UpgradeName",
            "US UpgradeDescription",
            "JP UpgradeDescription",
            "CN UpgradeDescription",
        ]
        source = Table(
            "backers",
            [headers.copy(), ["", "michael", "Michael", "マイケル", "마이클", "Grave", "墓", "묘지"]],
            None,
            None,
        )
        target = Table(
            "backers",
            [headers.copy(), ["", "michael", "Michael", "マイケル", "迈克尔", "Grave", "墓", "坟墓"]],
            None,
            None,
        )

        translate_table(source, target, {}, set())

        self.assertEqual(int(target.rows[0][0]), BACKERS_LOCAL_VERSION)
        self.assertEqual(target.rows[1][2], target.rows[1][4])
        self.assertEqual(target.rows[1][5], target.rows[1][7])


if __name__ == "__main__":
    unittest.main()
