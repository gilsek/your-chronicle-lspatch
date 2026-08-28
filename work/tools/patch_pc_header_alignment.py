#!/usr/bin/env python3
"""Center the established PC section/header components in Mac 2.7.14 level1."""

from __future__ import annotations

import subprocess
import struct
import tempfile
from pathlib import Path

from patch_party_layout import AssetGraph


TOOLS = Path(__file__).resolve().parent
ASSET_TOOL = TOOLS / "pc_scene_labels_assets_tools" / "pc_scene_labels_assets_tools.csproj"

# Section/menu header components in the current Mac level1. These
# are intentionally explicit: ordinary buttons, dialogue text, and numeric
# labels are not part of this alignment pass.
TMP_TYPE_HASH = bytes.fromhex("cf62aad97f6c2dd5d482e2509c6c9528")
TARGET_PATHS = (
    "Canvas/InnerCanvas/ToggleGroupCanvasCanvas/LabelBackImage(CM)/[Text (TMP)]MainMenu",
    "Canvas/FullScreenCanvas/StatisticsPanel(CM)/[Text (TMP)]Name_statistics(CM)",
    "Canvas/InnerCanvas/MainCanvas/[View]Main/TopCanvas/[Horizontal]Canvas/[Upgrade]BackImage(CM)/[Text (TMP)]UpgradeAction",
    "Canvas/InnerCanvas/MainCanvas/[View]Main/TopCanvas/[Horizontal]Canvas/[Loop]BackImage(CM)/[Text (TMP)]LoopAction",
    "Canvas/InnerCanvas/MainCanvas/[View]Main/TopCanvas/[Horizontal]Canvas/[Next]BackImage(CM)/[Text (TMP)]NextAction",
    "Canvas/InnerCanvas/MainCanvas/[View]Main/TopCanvas/[Horizontal]Canvas/[Dungeon]BackImage(CM)/[Text (TMP)]Dungeon",
    "Canvas/InnerCanvas/MainCanvas/[View]Main/TopCanvas/[Horizontal]Canvas/[Instant]BackImage(CM)/[Text (TMP)]InstantAction",
    "Canvas/InnerCanvas/MainCanvas/[View]Main/TopCanvas/[Horizontal]Canvas/[Area]BackImage(CM)/[Text (TMP)]Area",
    "Canvas/InnerCanvas/MainCanvas/[View]RoutineParent/[Canvas]Views/[View]Wrath/OverHeader/[Text (TMP)]Menu",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]Bestiary/[Canvas]BestiaryDisplay/[Canvas]PictureMenu/BackImage(CM)/[Text (TMP)]PictureMenu",
    "Canvas/InnerCanvas/MainCanvas/[View]RoutineParent/[Canvas]Views/[View]HardMode/PrideLabel/[Text (TMP)]PrideMenu",
    "Canvas/InnerCanvas/MainCanvas/[View]Achievement/TopCanvas/BackImage2(CM)/[Text (TMP)]Menu",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/SkillCanvas/[Canvas]SkillListLabel/[Text (TMP)]SkillList(CM)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]StatusText/[Text]Name(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]SkillParty/[Text (TMP)]Skill(CM)",
    "Canvas/InnerCanvas/MainCanvas/[View]Shop/TopCanvas/BackImage2(CM)/[Text (TMP)]Menu",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/SkillCanvas/[Canvas]SkillFilter/[Image]BackGround/[Text (TMP)]Title",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyEquipment/[View]UniqueEquipmentInventory/[UniqueEqiupment]Header/[Text (TMP)]InventoryLabel",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]Title/[Text (TMP)]Title(CM)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]Title/[Text (TMP)]TitleList(CM)",
    "Canvas/InnerCanvas/MainCanvas/[View]Story/TopCanvas/BackImage2(CM)/[Text (TMP)]Menu",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]SkillCanavas/[Text]Name(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/TopCanvas/BackImage(CM)/[Text (TMP)]PartyMenu",
    "Canvas/InnerCanvas/MainCanvas/[View]RoutineParent/TopCanvas/[Routine]Header/BackImage2(CM)/[Text (TMP)]AbilityMenu",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]StatusText/[Text]Level(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]StatusText/[Text]HP(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]StatusText/[Text]Atk(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]StatusText/[Text]Def(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]StatusText/[Text]Matk(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]StatusText/[Text]Mdef(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]SkillCanavas/[Text]FirstLabel(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]SkillCanavas/[Text]SecondLabel(TMP)",
)


def header_reader(graph: AssetGraph, game_object: int):
    matches = [
        graph.objects[component.component.path_id]
        for component in graph.game_objects[game_object].m_Component
        if graph.objects[component.component.path_id].type.name == "MonoBehaviour"
        and graph.objects[component.component.path_id].serialized_type.old_type_hash == TMP_TYPE_HASH
    ]
    if len(matches) != 1:
        raise RuntimeError(f"expected one TMP header component, found {len(matches)}")
    return matches[0]


def target_readers(source: Path):
    graph = AssetGraph(source)
    paths: dict[str, list[int]] = {}
    for original in graph.game_objects:
        game_object = original
        names = []
        while game_object:
            names.append(str(graph.game_objects[game_object].m_Name))
            rect = graph.rect_by_game_object.get(game_object)
            if rect is None:
                break
            father = graph.objects[rect].read().m_Father.path_id
            game_object = graph.game_object_by_rect.get(father, 0)
        paths.setdefault("/".join(reversed(names)), []).append(original)
    readers = []
    for path in TARGET_PATHS:
        matches = paths.get(path, [])
        if len(matches) != 1:
            raise RuntimeError(f"expected one header at {path!r}, found {len(matches)}")
        readers.append(header_reader(graph, matches[0]))
    return readers


def alignment_field(reader) -> tuple[int, int]:
    raw = reader.get_raw_data()
    if len(raw) < 92:
        raise RuntimeError(f"header component is too short: {reader.path_id}")
    text_length = struct.unpack_from("<I", raw, 88)[0]
    offset = ((312 + text_length + 3) // 4) * 4
    if offset + 4 > len(raw):
        raise RuntimeError(f"alignment field is out of bounds: {reader.path_id}")
    return offset, struct.unpack_from("<i", raw, offset)[0]


def create_manifest(source: Path, manifest: Path) -> int:
    lines = []
    for reader in target_readers(source):
        alignment_offset, old_value = alignment_field(reader)
        lines.append(f"{reader.path_id}\t{alignment_offset}\t{old_value}\t2\n")
    manifest.write_text("".join(lines), encoding="ascii")
    return len(lines)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("input_level1", type=Path)
    parser.add_argument("output_level1", type=Path)
    args = parser.parse_args()
    if not args.input_level1.is_file():
        raise SystemExit(f"level1 not found: {args.input_level1}")
    if args.output_level1.exists():
        raise SystemExit(f"refusing to overwrite output: {args.output_level1}")

    with tempfile.NamedTemporaryFile(prefix="pc-header-alignment-", suffix=".tsv", delete=False) as handle:
        manifest = Path(handle.name)
    try:
        changed = create_manifest(args.input_level1, manifest)
        subprocess.run(
            [
                "dotnet",
                "run",
                "--project",
                str(ASSET_TOOL),
                "--configuration",
                "Release",
                "--",
                str(args.input_level1),
                str(args.output_level1),
                "int-manifest",
                str(manifest),
            ],
            check=True,
        )
        print(f"centered PC header components: {changed}")
    finally:
        manifest.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
