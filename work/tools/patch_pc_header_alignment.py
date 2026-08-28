#!/usr/bin/env python3
"""Center the established PC section/header components in Mac 2.7.14 level1."""

from __future__ import annotations

import subprocess
import struct
import tempfile
from pathlib import Path

import UnityPy

from patch_pc_scene_static_text import current_m_text, game_object_path_id
from patch_pc_textassets import close_environment


TOOLS = Path(__file__).resolve().parent
ASSET_TOOL = TOOLS / "pc_scene_labels_assets_tools" / "pc_scene_labels_assets_tools.csproj"

# Section/menu header components in the clean Mac 2.7.14 level1. These
# are intentionally explicit: ordinary buttons, dialogue text, and numeric
# labels are not part of this alignment pass.
TARGET_IDS = {
    9222,  # Main Menu
    9237,  # Statistics
    9337,  # Upgrade Action
    9339,  # Loop Action
    9338,  # Next Action
    9333,  # Dungeon
    9336,  # Instant Action
    9335,  # Area
    9347,  # Wrath Menu
    9364,  # Picture Menu
    9496,  # Pride Menu
    9589,  # Shop Menu
    9703,  # Skill List
    9692,  # Status Name
    9762,  # Skill
    9782,  # Shop Menu
    9784,  # Skill Filter
    9814,  # Inventory
    9830,  # Title
    9829,  # Title List
    9981,  # Story Menu
    9992,  # Skill Name
    10022,  # Party Menu
    10045,  # Routine Menu
    9511,  # Status Level
    9386,  # HP
    9424,  # PATK / 물·공
    9390,  # PDEF / 물·방
    9395,  # MATK / 마·공
    9904,  # MDEF / 마·방
    9521,  # Default Skill
    9826,  # Preferred Skill
}

TARGET_PATHS = (
    "Canvas/InnerCanvas/ToggleGroupCanvasCanvas/LabelBackImage(CM)/[Text (TMP)]MainMenu",
    "Canvas/FullScreenCanvas/StatisticsPanel(CM)/[Text (TMP)]Name_statistics(CM)",
    "Canvas/InnerCanvas/MainCanvas/[View]Main/TopCanvas/[Horizontal]Canvas/[Dungeon]BackImage(CM)/[Text (TMP)]Dungeon",
    "Canvas/InnerCanvas/MainCanvas/[View]Main/TopCanvas/[Horizontal]Canvas/[Area]BackImage(CM)/[Text (TMP)]Area",
    "Canvas/InnerCanvas/MainCanvas/[View]Main/TopCanvas/[Horizontal]Canvas/[Instant]BackImage(CM)/[Text (TMP)]InstantAction",
    "Canvas/InnerCanvas/MainCanvas/[View]Main/TopCanvas/[Horizontal]Canvas/[Upgrade]BackImage(CM)/[Text (TMP)]UpgradeAction",
    "Canvas/InnerCanvas/MainCanvas/[View]Main/TopCanvas/[Horizontal]Canvas/[Next]BackImage(CM)/[Text (TMP)]NextAction",
    "Canvas/InnerCanvas/MainCanvas/[View]Main/TopCanvas/[Horizontal]Canvas/[Loop]BackImage(CM)/[Text (TMP)]LoopAction",
    "Canvas/InnerCanvas/MainCanvas/[View]RoutineParent/[Canvas]Views/[View]Wrath/OverHeader/[Text (TMP)]Menu",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]Bestiary/[Canvas]BestiaryDisplay/[Canvas]PictureMenu/BackImage(CM)/[Text (TMP)]PictureMenu",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]StatusText/[Text]HP(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]StatusText/[Text]Def(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]StatusText/[Text]Matk(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]StatusText/[Text]Atk(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]RoutineParent/[Canvas]Views/[View]HardMode/PrideLabel/[Text (TMP)]PrideMenu",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]StatusText/[Text]Level(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]SkillCanavas/[Text]FirstLabel(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]Achievement/TopCanvas/BackImage2(CM)/[Text (TMP)]Menu",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]StatusText/[Text]Name(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/SkillCanvas/[Canvas]SkillListLabel/[Text (TMP)]SkillList(CM)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]SkillParty/[Text (TMP)]Skill(CM)",
    "Canvas/InnerCanvas/MainCanvas/[View]Shop/TopCanvas/BackImage2(CM)/[Text (TMP)]Menu",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/SkillCanvas/[Canvas]SkillFilter/[Image]BackGround/[Text (TMP)]Title",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyEquipment/[View]UniqueEquipmentInventory/[UniqueEqiupment]Header/[Text (TMP)]InventoryLabel",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]SkillCanavas/[Text]SecondLabel(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]Title/[Text (TMP)]TitleList(CM)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]Title/[Text (TMP)]Title(CM)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]StatusText/[Text]Mdef(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]Story/TopCanvas/BackImage2(CM)/[Text (TMP)]Menu",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/[Canvas]Views/[View]PartyMain/PartyLabelCanvas/[Canvas]SkillCanavas/[Text]Name(TMP)",
    "Canvas/InnerCanvas/MainCanvas/[View]PartyParent/TopCanvas/BackImage(CM)/[Text (TMP)]PartyMenu",
    "Canvas/InnerCanvas/MainCanvas/[View]RoutineParent/TopCanvas/[Routine]Header/BackImage2(CM)/[Text (TMP)]AbilityMenu",
)


def alignment_field(reader) -> tuple[int, int]:
    raw = reader.get_raw_data()
    if len(raw) < 92:
        raise RuntimeError(f"header component is too short: {reader.path_id}")
    text_length = struct.unpack_from("<I", raw, 88)[0]
    offset = ((312 + text_length + 3) // 4) * 4
    if offset + 4 > len(raw):
        raise RuntimeError(f"alignment field is out of bounds: {reader.path_id}")
    return offset, struct.unpack_from("<i", raw, offset)[0]


def target_components(environment: UnityPy.Environment) -> list:
    objects = {reader.path_id: reader for reader in environment.objects}
    names: dict[int, str] = {}
    transform_by_go: dict[int, int] = {}
    go_by_transform: dict[int, int] = {}
    for reader in environment.objects:
        if reader.type.name != "GameObject":
            continue
        data = reader.read()
        names[reader.path_id] = str(data.m_Name)
        for component in data.m_Component:
            component_reader = objects[component.component.path_id]
            if component_reader.type.name in {"Transform", "RectTransform"}:
                transform_by_go[reader.path_id] = component_reader.path_id
                go_by_transform[component_reader.path_id] = reader.path_id
                break

    def path_for(go_id: int) -> str:
        parts = []
        seen = set()
        while go_id and go_id not in seen:
            seen.add(go_id)
            parts.append(names.get(go_id, f"#{go_id}"))
            transform_id = transform_by_go.get(go_id)
            if not transform_id:
                break
            go_id = go_by_transform.get(objects[transform_id].read().m_Father.path_id, 0)
        return "/".join(reversed(parts))

    go_by_path: dict[str, list[int]] = {}
    for go_id in names:
        go_by_path.setdefault(path_for(go_id), []).append(go_id)
    result = []
    for path in TARGET_PATHS:
        game_objects = go_by_path.get(path, [])
        if len(game_objects) != 1:
            raise RuntimeError(f"header hierarchy path not found or ambiguous: {path}")
        go_id = game_objects[0]
        candidates = []
        for reader in environment.objects:
            if reader.type.name != "MonoBehaviour" or game_object_path_id(reader) != go_id:
                continue
            if current_m_text(reader) is None:
                continue
            try:
                alignment_field(reader)
            except RuntimeError:
                continue
            candidates.append(reader)
        if len(candidates) != 1:
            raise RuntimeError(f"expected one TMP header component at {path}, found {len(candidates)}")
        result.append(candidates[0])
    return result


def create_manifest(source: Path, manifest: Path) -> int:
    environment = UnityPy.load(str(source))
    lines = []
    for reader in target_components(environment):
        path_id = reader.path_id
        alignment_offset, old_value = alignment_field(reader)
        lines.append(f"{path_id}\t{alignment_offset}\t{old_value}\t2\n")
    manifest.write_text("".join(lines), encoding="ascii")
    close_environment(environment)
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
