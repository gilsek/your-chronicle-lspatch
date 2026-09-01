#!/usr/bin/env python3
"""Build and validate a current Mac patch from the official v1.006 translation donor."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

import UnityPy

TOOLS = Path(__file__).resolve().parent
WORKSPACE = TOOLS.parents[1]
SOURCE_MANIFEST = WORKSPACE / "work/translation/mac_2.7.16_source.json"
OVERRIDES = WORKSPACE / "work/translation/mac_2.7.16_overrides.csv"
EXPECTED_FILES = (
    "resources.assets",
    "resources.assets.resS",
    "sharedassets0.assets",
    "sharedassets0.assets.resS",
    "sharedassets1.assets",
    "sharedassets1.assets.resS",
    "level0",
    "level1",
)
PATCHED_ASSETS = ("resources.assets", "sharedassets0.assets", "sharedassets1.assets", "level0", "level1")

import sys

sys.path.insert(0, str(TOOLS))
from patch_pc_scene_static_text import (  # noqa: E402
    ASSET_FILES,
    ASSET_TOOL,
    current_m_text,
    game_object_path_id,
    load_fixed_labels,
    manifest_for,
)
from patch_pc_header_alignment import (  # noqa: E402
    alignment_field,
    create_manifest as create_alignment_manifest,
    target_readers as header_readers,
)
from patch_party_layout import apply_party_layout, validate_party_layout  # noqa: E402
from rebuild_pretendard_tmp_font import (  # noqa: E402
    ATLAS_NAME as PRETENDARD_ATLAS_NAME,
    FONT_NAME as PRETENDARD_FONT_NAME,
    MATERIAL_NAME as PRETENDARD_MATERIAL_NAME,
    PADDING as PRETENDARD_PADDING,
    POINT_SIZE as PRETENDARD_POINT_SIZE,
    RENDER_MODE as PRETENDARD_RENDER_MODE,
    NORMAL_STYLE,
    make_font_node,
    rebuild_pretendard_font,
)
from patch_pc_textassets import (  # noqa: E402
    BACKERS_LOCAL_VERSION,
    FONT_NAME,
    MONOBEHAVIOUR_HEADER_SIZE,
    identity_header,
    language_groups,
    load_overrides,
    load_tables,
    port_assets,
    row_value,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_inputs(release_zip: Path, current_root: Path, manifest: dict, platform: str = "macos") -> None:
    if manifest.get("platform") != platform:
        raise RuntimeError(f"{platform} build requires a {platform} source manifest")
    if sha256(release_zip) != manifest["v1.006_zip_sha256"]:
        raise RuntimeError("official v1.006 ZIP hash mismatch")
    for name, expected in manifest["clean_files"].items():
        path = current_root / name
        if not path.is_file() or sha256(path) != expected:
            raise RuntimeError(f"clean Steam source mismatch: {name}")


def patch_static_assets(input_root: Path, output_root: Path) -> dict[str, int]:
    output_root.mkdir()
    for name in ("resources.assets", "resources.assets.resS"):
        shutil.copy2(input_root / name, output_root / name)
    labels = load_fixed_labels()
    counts: dict[str, int] = {}
    with tempfile.TemporaryDirectory(prefix="yc-static-manifests-") as temp:
        temp = Path(temp)
        for asset_name in ASSET_FILES:
            source = input_root / asset_name
            destination = output_root / asset_name
            patch_manifest = temp / f"{asset_name}.tsv"
            changed = manifest_for(source, labels, patch_manifest)
            counts[asset_name] = changed
            if changed:
                subprocess.run(
                    [
                        "dotnet",
                        "run",
                        "--project",
                        str(ASSET_TOOL),
                        "--configuration",
                        "Release",
                        "--",
                        str(source),
                        str(destination),
                        "manifest",
                        str(patch_manifest),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
            else:
                shutil.copy2(source, destination)
            sidecar = input_root / f"{asset_name}.resS"
            if sidecar.is_file():
                shutil.copy2(sidecar, output_root / sidecar.name)
        alignment_manifest = temp / "level1-alignment.tsv"
        aligned_level1 = temp / "level1-aligned"
        counts["level1_alignment"] = create_alignment_manifest(output_root / "level1", alignment_manifest)
        subprocess.run(
            [
                "dotnet",
                "run",
                "--project",
                str(ASSET_TOOL),
                "--configuration",
                "Release",
                "--",
                str(output_root / "level1"),
                str(aligned_level1),
                "int-manifest",
                str(alignment_manifest),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        aligned_level1.replace(output_root / "level1")
        for name, count in apply_party_layout(output_root).items():
            counts[f"party_layout_{name}"] = count
    return counts


def fixed_label_values() -> list[str]:
    source = (TOOLS / "patch_level_scene_text.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "KO" for target in node.targets
        ):
            return list(ast.literal_eval(node.value).values())
    raise RuntimeError("KO static-label map not found")


def validate_overrides(output_root: Path, overrides_path: Path = OVERRIDES) -> None:
    overrides = load_overrides(overrides_path)
    tables, _ = load_tables(output_root)
    for (name, identity, field, match_en), expected in overrides.items():
        table = tables[name]
        headers = table.rows[0]
        groups, _ = language_groups(headers)
        key_header = identity_header(headers)
        rows = [
            row
            for row in table.rows[1:]
            if row_value(row, headers, key_header) == identity
            and (not match_en or re.sub(r"\s+", "", row_value(row, headers, groups[field].get("en"))) == match_en)
        ]
        if not rows:
            raise RuntimeError(f"override row missing from output: {name}:{identity}")
        target_header = groups[field]["zh"]
        if any(row_value(row, headers, target_header) != expected for row in rows):
            raise RuntimeError(f"override validation failed: {name}:{identity}:{field}")

    backers = tables["backers"]
    if int(backers.rows[0][0]) != BACKERS_LOCAL_VERSION:
        raise RuntimeError("backers local version guard was not applied")
    headers = backers.rows[0]
    groups, _ = language_groups(headers)
    for row in backers.rows[1:]:
        for field in ("UpgradeName", "UpgradeDescription"):
            if row_value(row, headers, groups[field]["en"]) != row_value(row, headers, groups[field]["zh"]):
                raise RuntimeError(f"backers runtime-language mirror failed: {row_value(row, headers, 'id')}:{field}")

    cjk_findings = []
    for name, table in tables.items():
        headers = table.rows[0]
        groups, _ = language_groups(headers)
        key_header = identity_header(headers)
        for index, row in enumerate(table.rows[1:], 2):
            identity = row_value(row, headers, key_header) if key_header else str(index)
            for field, group in groups.items():
                value = row_value(row, headers, group.get("zh"))
                if re.search(r"[\u4e00-\u9fff]", value) and not (
                    name == "yc_version_list" and identity == "2.3.2" and field == "name"
                ):
                    cjk_findings.append(f"{name}:{identity}:{field}")
    if cjk_findings:
        raise RuntimeError(f"untranslated CJK remains in Korean columns: {cjk_findings[:10]}")


def visible_labels(path: Path) -> set[tuple[str, str]]:
    environment = UnityPy.load(str(path))
    game_objects = {
        reader.path_id: str(reader.peek_name())
        for reader in environment.objects
        if reader.type.name == "GameObject"
    }
    result = set()
    for reader in environment.objects:
        if reader.type.name != "MonoBehaviour":
            continue
        value = current_m_text(reader)
        if value is not None:
            result.add((game_objects.get(game_object_path_id(reader), ""), value))
    return result


def validate_static_labels(output_root: Path) -> None:
    expected = {
        "level1": {
            ("[Text]Def(TMP)", "물·방"),
            ("[Text]Matk(TMP)", "마·공"),
            ("[Text]Atk(TMP)", "물·공"),
            ("[Text]Mdef(TMP)", "마·방"),
            ("[Text (TMP)]PrivacyPolicy", "개인정보 처리방침"),
        },
        "sharedassets0.assets": {
            ("Text (TMP)", "한국어"),
            ("Label", "개인정보 처리방침을 읽었으며 이에 동의합니다"),
            ("[Text]OpenPrivacyPolicy", "개인정보 처리방침 보기"),
            ("Text (TMP)", "로그아웃"),
        },
        "sharedassets1.assets": {
            ("[Text]Def(TMP)", "물·방"),
            ("[Text]Matk(TMP)", "마·공"),
            ("[Text]Atk(TMP)", "물·공"),
            ("[Text]Mdef(TMP)", "마·방"),
            ("[Text (TMP)]PrivacyPolicy", "개인정보 처리방침"),
        },
    }
    forbidden = {"中文", "Privacy Policy", "I have read and agreed to the Privacy Policy", "View Privacy Policy", "Logout"}
    for name, required in expected.items():
        labels = visible_labels(output_root / name)
        missing = required - labels
        if missing:
            raise RuntimeError(f"static labels missing from {name}: {sorted(missing)}")
        leftovers = sorted(value for _, value in labels if value in forbidden)
        if leftovers:
            raise RuntimeError(f"untranslated static labels remain in {name}: {leftovers}")


def validate_header_alignment(output_root: Path) -> None:
    wrong = {}
    for reader in header_readers(output_root / "level1"):
        value = alignment_field(reader)[1]
        if value != 2:
            wrong[reader.path_id] = value
    if wrong:
        raise RuntimeError(f"PC headers are not centered: {wrong}")


def validate_font(
    current_root: Path,
    output_root: Path,
    node=None,
    platform: str = "macos",
    overrides_path: Path = OVERRIDES,
) -> dict[str, int | float | str]:
    current = UnityPy.load(str(current_root / "sharedassets0.assets"))
    output = UnityPy.load(str(output_root / "sharedassets0.assets"))
    output_font = next(
        reader
        for reader in output.objects
        if reader.type.name == "MonoBehaviour" and str(reader.peek_name()) == PRETENDARD_FONT_NAME
    )
    output_raw = output_font.get_raw_data()
    current_font = next(
        reader
        for reader in current.objects
        if reader.type.name == "MonoBehaviour" and str(reader.peek_name()) == FONT_NAME
    )
    if output_raw[:MONOBEHAVIOUR_HEADER_SIZE] != current_font.get_raw_data()[:MONOBEHAVIOUR_HEADER_SIZE]:
        raise RuntimeError("Pretendard font did not preserve the current MonoBehaviour header")
    if current_font.path_id != output_font.path_id:
        raise RuntimeError("current font object ID was not preserved")

    font = output_font.parse_as_dict(node=node or make_font_node(current_root), check_read=False)
    face = font["m_FaceInfo"]
    if (face["m_FamilyName"], face["m_StyleName"], face["m_PointSize"]) != (
        "Pretendard",
        "Regular",
        float(PRETENDARD_POINT_SIZE),
    ):
        raise RuntimeError(f"unexpected Pretendard face settings: {face}")
    if (font["m_AtlasPadding"], font["m_AtlasRenderMode"]) != (PRETENDARD_PADDING, PRETENDARD_RENDER_MODE):
        raise RuntimeError("Pretendard atlas settings were not preserved")
    if font["normalSpacingOffset"] != 0.0 or not math.isclose(
        font["normalStyle"], NORMAL_STYLE, abs_tol=1e-6
    ):
        raise RuntimeError("unexpected Pretendard spacing or weight tuning")

    glyphs = {int(entry["m_Index"]): entry for entry in font["m_GlyphTable"]}
    font_characters = {chr(int(entry["m_Unicode"])) for entry in font["m_CharacterTable"]}
    bad_metrics = []
    for character in font["m_CharacterTable"]:
        metrics = glyphs[int(character["m_GlyphIndex"])]["m_Metrics"]
        if float(metrics["m_Width"]) <= 0 or float(metrics["m_Height"]) <= 0:
            bad_metrics.append(chr(int(character["m_Unicode"])))
    if bad_metrics:
        raise RuntimeError(f"Pretendard glyphs have empty metrics: {''.join(bad_metrics)}")

    atlas = next(
        reader.read()
        for reader in output.objects
        if reader.type.name == "Texture2D" and str(reader.peek_name()) == PRETENDARD_ATLAS_NAME
    )
    if atlas.m_StreamData.path:
        raise RuntimeError("Pretendard atlas unexpectedly uses streamed data")

    material = next(
        reader.read_typetree()
        for reader in output.objects
        if reader.type.name == "Material" and str(reader.peek_name()) == PRETENDARD_MATERIAL_NAME
    )
    floats = dict(material["m_SavedProperties"]["m_Floats"])
    if floats.get("_GradientScale") != float(PRETENDARD_PADDING + 1):
        raise RuntimeError("Pretendard material gradient scale does not match atlas padding")

    tables, _ = load_tables(output_root)
    texts = list(load_overrides(overrides_path).values()) + fixed_label_values()
    for table in tables.values():
        headers = table.rows[0]
        groups, _ = language_groups(headers)
        for row in table.rows[1:]:
            texts.extend(row_value(row, headers, group.get("zh")) for group in groups.values())
    missing = sorted({character for value in texts for character in value if "가" <= character <= "힣"} - font_characters)
    if missing:
        raise RuntimeError(f"font is missing Korean characters: {''.join(missing)}")
    return {
        "font": PRETENDARD_FONT_NAME,
        "output_path_id": output_font.path_id,
        "atlas_path_id": int(font["m_AtlasTextures"][0]["m_PathID"]),
        "characters": len(font_characters),
        "point_size": float(face["m_PointSize"]),
        "padding": int(font["m_AtlasPadding"]),
        "normal_spacing_offset": float(font["normalSpacingOffset"]),
        "normal_style": float(font["normalStyle"]),
    }


def validate_output(
    source_root: Path,
    current_root: Path,
    output_root: Path,
    node=None,
    platform: str = "macos",
    overrides_path: Path = OVERRIDES,
) -> dict:
    missing = [name for name in EXPECTED_FILES if not (output_root / name).is_file()]
    if missing:
        raise RuntimeError(f"output files missing: {missing}")
    for name in PATCHED_ASSETS:
        UnityPy.load(str(output_root / name))
        if sha256(source_root / name) == sha256(output_root / name):
            raise RuntimeError(f"whole v1.006 asset was copied: {name}")
    validate_overrides(output_root, overrides_path)
    validate_static_labels(output_root)
    validate_header_alignment(output_root)
    validate_party_layout(output_root / "level1", output_root / "sharedassets1.assets")
    return {
        "font": validate_font(
            current_root,
            output_root,
            node=node,
            platform=platform,
            overrides_path=overrides_path,
        )
    }


def build(
    release_zip: Path,
    current_root: Path,
    output_root: Path,
    *,
    manifest_path: Path = SOURCE_MANIFEST,
    overrides_path: Path = OVERRIDES,
    platform: str = "macos",
    node=None,
    port_source_font: bool = True,
) -> dict:
    if output_root.exists():
        raise RuntimeError(f"refusing to overwrite output: {output_root}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    verify_inputs(release_zip, current_root, manifest, platform=platform)
    font_node = node or make_font_node(current_root)
    with tempfile.TemporaryDirectory(prefix="yc-mac-v1006-port-") as temp:
        temp = Path(temp)
        with zipfile.ZipFile(release_zip) as archive:
            archive.extractall(temp / "release")
        source_root = temp / "release/YourChronicle.app/Contents/Resources/Data"
        if not source_root.is_dir():
            raise RuntimeError("official v1.006 Data directory not found in ZIP")
        intermediate = temp / "intermediate"
        asset_stats = port_assets(
            source_root,
            current_root,
            intermediate,
            overrides_path,
            port_source_font=port_source_font,
        )
        font_asset = temp / "sharedassets0.assets-pretendard"
        font_stats = rebuild_pretendard_font(
            intermediate / "sharedassets0.assets",
            font_asset,
            None,
            node=font_node,
            normal_style=NORMAL_STYLE,
            overrides_path=overrides_path,
        )
        font_asset.replace(intermediate / "sharedassets0.assets")
        for name in ("level0", "level1"):
            shutil.copy2(current_root / name, intermediate / name)
        static_counts = patch_static_assets(intermediate, output_root)
        validation = validate_output(
            source_root,
            current_root,
            output_root,
            node=font_node,
            platform=platform,
            overrides_path=overrides_path,
        )

    result = {
        "source": manifest,
        "asset_stats": asset_stats,
        "font": font_stats,
        "static_labels": static_counts,
        "validation": validation,
        "output_sha256": {name: sha256(output_root / name) for name in EXPECTED_FILES},
    }
    (output_root / "build-manifest.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release_zip", type=Path)
    parser.add_argument("current_data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--manifest", type=Path, default=SOURCE_MANIFEST)
    parser.add_argument("--overrides", type=Path, default=OVERRIDES)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = build(
        args.release_zip,
        args.current_data,
        args.output,
        manifest_path=args.manifest,
        overrides_path=args.overrides,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
