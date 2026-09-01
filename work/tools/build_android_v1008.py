#!/usr/bin/env python3
"""Build a side-by-side APK from clean current Android split APKs."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
import zipfile
from io import StringIO
from pathlib import Path

import UnityPy


TOOLS = Path(__file__).resolve().parent
WORKSPACE = TOOLS.parents[1]
SOURCE_MANIFEST = WORKSPACE / "work/translation/android_2.7.16_source.json"
OVERRIDES = WORKSPACE / "work/translation/mac_2.7.16_overrides.csv"
SPLIT_SIZE = 1024 * 1024
MERGED_ASSETS = ("sharedassets0.assets", "sharedassets1.assets", "level1")

import sys

sys.path.insert(0, str(TOOLS))
from build_mac_v1006_port import validate_header_alignment, validate_static_labels  # noqa: E402
from build_side_by_side_universal_apk import ZIPALIGN, build_unsigned  # noqa: E402
from patch_party_layout import apply_party_layout, validate_party_layout  # noqa: E402
from patch_pc_header_alignment import ASSET_TOOL, create_manifest as create_alignment_manifest  # noqa: E402
from patch_pc_scene_static_text import ASSET_FILES, load_fixed_labels, manifest_for  # noqa: E402
from patch_pc_textassets import (  # noqa: E402
    TABLE_NAMES,
    Table,
    decode_text_asset,
    identity_header,
    language_groups,
    load_overrides,
    load_tables,
    row_value,
    save_table,
    text,
    translate_table,
)
from rebuild_pretendard_tmp_font import (  # noqa: E402
    ANDROID_HANGUL_GLYPH_GAP,
    NORMAL_STYLE,
    SOURCE_FONT_NAME,
    make_font_node_from_il2cpp,
    rebuild_android_pretendard_font,
    required_characters,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_inputs(
    base_apk: Path,
    abi_apk: Path,
    release_zip: Path,
    manifest_path: Path = SOURCE_MANIFEST,
) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("platform") != "android":
        raise RuntimeError("Android build requires an android source manifest")
    expected = manifest["apk_sha256"]
    actual = {"base.apk": sha256(base_apk), "split_config.arm64_v8a.apk": sha256(abi_apk)}
    if actual != expected:
        raise RuntimeError(f"clean Android source mismatch: {actual}")
    if sha256(release_zip) != manifest["v1.006_zip_sha256"]:
        raise RuntimeError("official v1.006 ZIP hash mismatch")
    return manifest


def split_parts(data_root: Path, stem: str) -> list[Path]:
    return sorted(
        data_root.glob(f"{stem}.split*"),
        key=lambda path: int(path.name.rsplit("split", 1)[1]),
    )


def merge_asset(data_root: Path, stem: str) -> int:
    parts = split_parts(data_root, stem)
    if not parts:
        raise RuntimeError(f"split asset not found: {stem}")
    with (data_root / stem).open("wb") as output:
        for part in parts:
            with part.open("rb") as source:
                shutil.copyfileobj(source, output)
    return len(parts)


def resplit_asset(data_root: Path, stem: str, *, keep_merged: bool = False) -> int:
    source = data_root / stem
    old_parts = split_parts(data_root, stem)
    for part in old_parts:
        part.unlink()
    count = 0
    with source.open("rb") as handle:
        while chunk := handle.read(SPLIT_SIZE):
            (data_root / f"{stem}.split{count}").write_bytes(chunk)
            count += 1
    if not keep_merged:
        source.unlink()
    return count


def android_tables(data_root: Path) -> tuple[dict[str, Table], dict[Path, UnityPy.Environment]]:
    candidates = sorted(path for path in data_root.iterdir() if path.is_file() and len(path.name) == 32)
    candidates.extend(data_root / name for name in ("sharedassets0.assets", "sharedassets1.assets"))
    tables: dict[str, Table] = {}
    environments: dict[Path, UnityPy.Environment] = {}
    for path in candidates:
        environment = UnityPy.load(str(path))
        found = False
        for reader in environment.objects:
            if reader.type.name != "TextAsset":
                continue
            name = str(reader.peek_name())
            if not (name.startswith("[Translation]") or name in TABLE_NAMES):
                continue
            if name in tables:
                raise RuntimeError(f"duplicate Android translation table: {name}")
            plain, key = decode_text_asset(name, text(reader.read().m_Script))
            tables[name] = Table(name, list(csv.reader(StringIO(plain, newline=""))), key, reader)
            found = True
        if found:
            environments[path] = environment
    return tables, environments


def patch_translations(
    source_root: Path,
    data_root: Path,
    overrides_path: Path = OVERRIDES,
) -> dict[str, int]:
    source_tables, _ = load_tables(source_root)
    target_tables, environments = android_tables(data_root)
    if set(source_tables) - set(target_tables):
        raise RuntimeError(
            f"translation table mismatch: source_only={sorted(set(source_tables) - set(target_tables))}, "
            f"target_only={sorted(set(target_tables) - set(source_tables))}"
        )
    overrides = load_overrides(overrides_path)
    used: set[tuple[str, ...]] = set()
    changed = new_rows = 0
    for name, target in sorted(target_tables.items()):
        table_changed, table_new = translate_table(source_tables.get(name), target, overrides, used)
        changed += table_changed
        new_rows += table_new
        save_table(target)
    if set(overrides) != used:
        raise RuntimeError(f"unused translation overrides: {sorted(set(overrides) - used)}")

    with tempfile.TemporaryDirectory(prefix="yc-android-textassets-") as output_value:
        output = Path(output_value)
        for path, environment in environments.items():
            environment.save(out_path=str(output))
            saved = output / path.name
            if not saved.is_file():
                raise RuntimeError(f"patched Android asset was not written: {path.name}")
            saved.replace(path)
    return {
        "tables": len(target_tables),
        "translated_fields": changed,
        "new_rows": new_rows,
    }


def patch_scene_assets(data_root: Path) -> dict[str, int]:
    labels = load_fixed_labels()
    counts: dict[str, int] = {}
    with tempfile.TemporaryDirectory(prefix="yc-android-scenes-") as temp_value:
        temp = Path(temp_value)
        for name in ASSET_FILES:
            source = data_root / name
            manifest = temp / f"{name}.tsv"
            output = temp / name
            counts[name] = manifest_for(source, labels, manifest)
            if counts[name]:
                subprocess.run(
                    [
                        "dotnet", "run", "--project", str(ASSET_TOOL), "--configuration", "Release", "--",
                        str(source), str(output), "manifest", str(manifest),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
                output.replace(source)

        manifest = temp / "level1-alignment.tsv"
        output = temp / "level1-aligned"
        counts["level1_alignment"] = create_alignment_manifest(data_root / "level1", manifest)
        subprocess.run(
            [
                "dotnet", "run", "--project", str(ASSET_TOOL), "--configuration", "Release", "--",
                str(data_root / "level1"), str(output), "int-manifest", str(manifest),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        output.replace(data_root / "level1")
    counts.update({f"party_{key}": value for key, value in apply_party_layout(data_root).items()})
    return counts


def validate_translations(data_root: Path, overrides_path: Path = OVERRIDES) -> None:
    tables, _ = android_tables(data_root)
    overrides = load_overrides(overrides_path)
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
        if not rows or any(row_value(row, headers, groups[field]["zh"]) != expected for row in rows):
            raise RuntimeError(f"Android override validation failed: {name}:{identity}:{field}")

    cjk = []
    for name, table in tables.items():
        headers = table.rows[0]
        groups, _ = language_groups(headers)
        for index, row in enumerate(table.rows[1:], 2):
            for field, group in groups.items():
                value = row_value(row, headers, group.get("zh"))
                if re.search(r"[\u4e00-\u9fff]", value) and not (
                    name == "yc_version_list" and row_value(row, headers, identity_header(headers)) == "2.3.2"
                ):
                    cjk.append(f"{name}:{index}:{field}")
    if cjk:
        raise RuntimeError(f"untranslated Android CJK remains: {cjk[:10]}")


def validate_font(
    data_root: Path,
    node,
    overrides_path: Path = OVERRIDES,
) -> dict[str, int | float | str]:
    environment = UnityPy.load(str(data_root / "sharedassets0.assets"))
    reader = next(
        obj for obj in environment.objects
        if obj.type.name == "MonoBehaviour" and str(obj.peek_name()) == SOURCE_FONT_NAME
    )
    font = reader.parse_as_dict(node=node, check_read=False)
    characters = {int(item["m_Unicode"]) for item in font["m_CharacterTable"]}
    expected = {ord(character) for character in required_characters(overrides_path)}
    if not expected <= characters or (
        len(font["m_CharacterTable"]),
        len(font["m_GlyphTable"]),
        len(font["m_UsedGlyphRects"]),
        len(font["m_FreeGlyphRects"]),
    ) != (20928, 20927, 20927, 995):
        raise RuntimeError("Android Pretendard font validation failed")
    if not math.isclose(font["normalStyle"], NORMAL_STYLE, abs_tol=1e-6):
        raise RuntimeError("Android Pretendard weight tuning failed")
    glyphs = {int(item["m_Index"]): item for item in font["m_GlyphTable"]}
    for item in font["m_CharacterTable"]:
        codepoint = int(item["m_Unicode"])
        if codepoint not in expected or not 0xAC00 <= codepoint <= 0xD7A3:
            continue
        metrics = glyphs[int(item["m_GlyphIndex"])]["m_Metrics"]
        if not math.isclose(
            metrics["m_HorizontalBearingX"], ANDROID_HANGUL_GLYPH_GAP / 2, abs_tol=1e-5
        ) or not math.isclose(
            metrics["m_HorizontalAdvance"] - metrics["m_Width"],
            ANDROID_HANGUL_GLYPH_GAP,
            abs_tol=1e-5,
        ):
            raise RuntimeError("Android Pretendard Hangul spacing tuning failed")
    atlas = next(obj for obj in environment.objects if obj.path_id == int(font["m_AtlasTextures"][0]["m_PathID"]))
    material = next(obj for obj in environment.objects if obj.path_id == int(font["m_Material"]["m_PathID"]))
    names = (str(reader.peek_name()), str(atlas.peek_name()), str(material.peek_name()))
    if names != (
        "NotoSansSC-Light SDF",
        "NotoSansSC-Light SDF Atlas",
        "NotoSansSC-Light SDF Material",
    ):
        raise RuntimeError(f"Android font identities changed: {names}")
    return {
        "name": names[0],
        "characters": len(characters),
        "korean_characters": len(expected),
        "hangul_glyph_gap": ANDROID_HANGUL_GLYPH_GAP,
        "normal_style": float(font["normalStyle"]),
        "path_id": reader.path_id,
    }


def build(
    base_apk: Path,
    abi_apk: Path,
    release_zip: Path,
    output_root: Path,
    manifest_path: Path = SOURCE_MANIFEST,
    overrides_path: Path = OVERRIDES,
    patch_version: str = "v1.011",
) -> dict:
    if output_root.exists():
        raise RuntimeError(f"refusing to overwrite output: {output_root}")
    if not re.fullmatch(r"v\d+\.\d+", patch_version):
        raise RuntimeError(f"invalid patch version: {patch_version}")
    source_manifest = verify_inputs(base_apk, abi_apk, release_zip, manifest_path)
    output_root.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="yc-android-v1008-") as temp_value:
        temp = Path(temp_value)
        staging = temp / "staging"
        abi = temp / "abi"
        release = temp / "release"
        with zipfile.ZipFile(base_apk) as archive:
            archive.extractall(staging)
        with zipfile.ZipFile(abi_apk) as archive:
            archive.extractall(abi)
        with zipfile.ZipFile(release_zip) as archive:
            archive.extractall(release)
        data_root = staging / "assets/bin/Data"
        split_counts = {name: merge_asset(data_root, name) for name in MERGED_ASSETS}
        source_root = release / "YourChronicle.app/Contents/Resources/Data"
        if not source_root.is_dir():
            raise RuntimeError("official v1.006 Data directory not found")

        translation = patch_translations(source_root, data_root, overrides_path)
        node = make_font_node_from_il2cpp(
            abi / "lib/arm64-v8a/libil2cpp.so",
            data_root / "Managed/Metadata/global-metadata.dat",
        )
        font_output = temp / "sharedassets0.assets-pretendard"
        font = rebuild_android_pretendard_font(
            data_root / "sharedassets0.assets",
            font_output,
            node=node,
            overrides_path=overrides_path,
        )
        font_output.replace(data_root / "sharedassets0.assets")
        scenes = patch_scene_assets(data_root)

        validate_translations(data_root, overrides_path)
        validate_static_labels(data_root)
        validate_header_alignment(data_root)
        validate_party_layout(data_root / "level1", data_root / "sharedassets1.assets")
        font_validation = validate_font(data_root, node, overrides_path)
        output_splits = {
            name: resplit_asset(data_root, name, keep_merged=name == "sharedassets1.assets")
            for name in MERGED_ASSETS
        }

        unsigned = temp / "unsigned.apk"
        aligned = output_root / (
            f"your-chronicle-{source_manifest['game_version']}-ko-{patch_version}-aligned.apk"
        )
        build_unsigned(base_apk, abi_apk, staging, unsigned)
        with zipfile.ZipFile(unsigned, "a") as archive:
            archive.write(
                data_root / "sharedassets1.assets",
                "assets/bin/Data/sharedassets1.assets",
                compress_type=zipfile.ZIP_DEFLATED,
            )
        subprocess.run([str(ZIPALIGN), "-f", "-p", "4", str(unsigned), str(aligned)], check=True)

    result = {
        "source": source_manifest,
        "input_splits": split_counts,
        "output_splits": output_splits,
        "translation": translation,
        "font": font,
        "font_validation": font_validation,
        "scenes": scenes,
        "aligned_apk": aligned.name,
        "aligned_apk_sha256": sha256(aligned),
    }
    (output_root / "manifest.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_apk", type=Path)
    parser.add_argument("abi_apk", type=Path)
    parser.add_argument("release_zip", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--manifest", type=Path, default=SOURCE_MANIFEST)
    parser.add_argument("--overrides", type=Path, default=OVERRIDES)
    parser.add_argument("--patch-version", default="v1.011")
    args = parser.parse_args()
    print(
        json.dumps(
            build(
                args.base_apk,
                args.abi_apk,
                args.release_zip,
                args.output,
                args.manifest,
                args.overrides,
                args.patch_version,
            ),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
