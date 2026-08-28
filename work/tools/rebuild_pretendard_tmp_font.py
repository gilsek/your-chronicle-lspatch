#!/usr/bin/env python3
"""Rebuild the current Korean TMP font as a native-metric Pretendard SDF asset."""

from __future__ import annotations

import argparse
import copy
import csv
import math
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path

import UnityPy
from PIL import Image, ImageDraw, ImageFont
from TypeTreeGeneratorAPI import TypeTreeGenerator
from UnityPy.helpers.TypeTreeNode import TypeTreeNode


def close_environment(environment: UnityPy.Environment) -> None:
    """Release fsspec-backed UnityPy streams so Windows can replace the files."""
    seen: set[int] = set()

    def close_file(file) -> None:
        if id(file) in seen:
            return
        seen.add(id(file))
        for child in (getattr(file, "files", None) or {}).values():
            close_file(child)
        stream = getattr(getattr(file, "reader", None), "stream", None)
        close = getattr(stream, "close", None)
        if close is not None:
            close()

    for file in environment.files.values():
        close_file(file)


TOOLS = Path(__file__).resolve().parent
WORKSPACE = TOOLS.parents[1]
FONT_PATH = WORKSPACE / "work/fonts/pretendard/Pretendard-Regular.ttf"
WORKBOOK = WORKSPACE / "work/translation/translation_workbook.final.csv"
OVERRIDES = WORKSPACE / "work/translation/mac_2.7.14_overrides.csv"
SOURCE_FONT_NAME = "NotoSansSC-Light SDF"
FONT_NAME = "Pretendard-Regular SDF"
ATLAS_NAME = "Pretendard-Regular SDF Atlas"
MATERIAL_NAME = "Pretendard-Regular SDF Material"
POINT_SIZE = 86
PADDING = 9
HANGUL_GLYPH_GAP = -3.0
RENDER_MODE = 4169
ATLAS_SIZE = 8192
GAP = 1
ANDROID_POINT_SIZE = 40
ANDROID_PADDING = 2
ANDROID_SPREAD = 4.0
ANDROID_HANGUL_GLYPH_GAP = HANGUL_GLYPH_GAP * ANDROID_POINT_SIZE / POINT_SIZE
NORMAL_STYLE = 0.35


def make_font_node_from_il2cpp(il2cpp: Path, metadata: Path) -> TypeTreeNode:
    if not il2cpp.is_file() or not metadata.is_file():
        raise RuntimeError("current IL2CPP files were not found")
    generator = TypeTreeGenerator("6000.0.58f2", generator="AssetsTools")
    generator.load_il2cpp(il2cpp.read_bytes(), metadata.read_bytes())
    nodes = generator.get_nodes("Unity.TextMeshPro", "TMPro.TMP_FontAsset")
    return TypeTreeNode.from_list(
        [{**node.__dict__, "m_ByteSize": 0, "m_Version": 0} for node in nodes]
    )


def make_font_node(client_data: Path) -> TypeTreeNode:
    metadata = client_data / "il2cpp_data/Metadata/global-metadata.dat"
    game_assembly = client_data.parents[1] / "Frameworks/GameAssembly.dylib"
    if not metadata.is_file() or not game_assembly.is_file():
        raise RuntimeError("current Mac IL2CPP files were not found")
    with tempfile.TemporaryDirectory(prefix="yc-mac-typetree-") as temp:
        thin = Path(temp) / "GameAssembly.dylib"
        subprocess.run(
            ["lipo", "-thin", platform.machine(), str(game_assembly), "-output", str(thin)],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        return make_font_node_from_il2cpp(thin, metadata)


def make_windows_font_node(client_data: Path) -> TypeTreeNode:
    metadata = client_data / "il2cpp_data/Metadata/global-metadata.dat"
    game_assembly = client_data.parent / "GameAssembly.dll"
    if not metadata.is_file() or not game_assembly.is_file():
        raise RuntimeError("current Windows IL2CPP files were not found")
    return make_font_node_from_il2cpp(game_assembly, metadata)


def pack_rectangles(sizes: list[tuple[int, int]], width: int, height: int) -> list[tuple[int, int]]:
    positions: list[tuple[int, int]] = []
    x = y = row_height = 0
    for rect_width, rect_height in sizes:
        if rect_width > width or rect_height > height:
            raise RuntimeError(f"glyph cell exceeds atlas: {rect_width}x{rect_height}")
        if x and x + rect_width > width:
            x = 0
            y += row_height + GAP
            row_height = 0
        if y + rect_height > height:
            raise RuntimeError("Pretendard glyphs do not fit in the TMP atlas")
        positions.append((x, y))
        x += rect_width + GAP
        row_height = max(row_height, rect_height)
    return positions


def match_glyph_templates(sizes: list[tuple[int, int]], templates: list[dict]) -> list[dict]:
    """Assign the smallest fitting existing Android glyph cell to each size."""
    remaining = list(templates)
    assigned: list[dict | None] = [None] * len(sizes)
    for index in sorted(range(len(sizes)), key=lambda item: sizes[item][0] * sizes[item][1], reverse=True):
        width, height = sizes[index]
        fitting = [
            template
            for template in remaining
            if int(template["m_GlyphRect"]["m_Width"]) >= width
            and int(template["m_GlyphRect"]["m_Height"]) >= height
        ]
        if not fitting:
            raise RuntimeError(f"current Android TMP atlas has no {width}x{height} glyph cell")
        selected = min(
            fitting,
            key=lambda template: (
                int(template["m_GlyphRect"]["m_Width"]) * int(template["m_GlyphRect"]["m_Height"]),
                int(template["m_Index"]),
            ),
        )
        remaining.remove(selected)
        assigned[index] = selected
    return [template for template in assigned if template is not None]


def glyph_box(font: ImageFont.FreeTypeFont, character: str) -> tuple[int, int, int, int]:
    left, top, right, bottom = font.getbbox(character, anchor="ls")
    return int(left), int(top), int(right), int(bottom)


def required_characters() -> list[str]:
    values: list[str] = []
    for path in (WORKBOOK, OVERRIDES):
        with path.open(encoding="utf-8-sig", newline="") as handle:
            values.extend(row.get("ko", "") for row in csv.DictReader(handle))
    values.extend(chr(codepoint) for codepoint in range(0x3131, 0x3164))
    return sorted(
        {
            character
            for value in values
            for character in value
            if 0x3131 <= ord(character) <= 0x3163 or 0xAC00 <= ord(character) <= 0xD7A3
        },
        key=ord,
    )


def distance_field(mask: Image.Image, spread: float) -> Image.Image:
    width, height = mask.size
    pixels = list(mask.get_flattened_data())
    inside = [value >= 128 for value in pixels]
    if not any(inside):
        return Image.new("L", mask.size, 0)

    def distance_to(target_inside: bool) -> list[float]:
        infinity = spread + 8.0
        distances = [0.0 if value != target_inside else infinity for value in inside]
        diagonal = math.sqrt(2.0)
        for y in range(height):
            for x in range(width):
                index = y * width + x
                best = distances[index]
                if x:
                    best = min(best, distances[index - 1] + 1.0)
                if y:
                    best = min(best, distances[index - width] + 1.0)
                    if x:
                        best = min(best, distances[index - width - 1] + diagonal)
                    if x + 1 < width:
                        best = min(best, distances[index - width + 1] + diagonal)
                distances[index] = best
        for y in range(height - 1, -1, -1):
            for x in range(width - 1, -1, -1):
                index = y * width + x
                best = distances[index]
                if x + 1 < width:
                    best = min(best, distances[index + 1] + 1.0)
                if y + 1 < height:
                    best = min(best, distances[index + width] + 1.0)
                    if x + 1 < width:
                        best = min(best, distances[index + width + 1] + diagonal)
                    if x:
                        best = min(best, distances[index + width - 1] + diagonal)
                distances[index] = best
        return distances

    inside_distance = distance_to(True)
    outside_distance = distance_to(False)
    output = []
    for index, value in enumerate(inside):
        distance = min(inside_distance[index] if value else outside_distance[index], spread)
        level = 128 + distance / spread * 127 if value else 128 - distance / spread * 127
        output.append(max(0, min(255, round(level))))
    result = Image.new("L", mask.size)
    result.putdata(output)
    return result


def render_glyph(
    font: ImageFont.FreeTypeFont,
    character: str,
) -> tuple[Image.Image, dict[str, float]]:
    left, top, right, bottom = glyph_box(font, character)
    width = max(0, right - left)
    height = max(0, bottom - top)
    advance = float(font.getlength(character))
    if not width or not height:
        return Image.new("L", (1, 1), 0), {
            "m_Width": 0.0,
            "m_Height": 0.0,
            "m_HorizontalBearingX": float(left),
            "m_HorizontalBearingY": float(-top),
            "m_HorizontalAdvance": advance,
        }

    source = Image.new("L", (width, height), 0)
    ImageDraw.Draw(source).text(
        (-left, -top), character, font=font, fill=255, anchor="ls"
    )
    ink_box = source.getbbox()
    if ink_box is None:
        raise RuntimeError(f"Pretendard produced an empty glyph: {character}")
    ink = source.crop(ink_box)
    is_hangul = 0xAC00 <= ord(character) <= 0xD7A3
    metrics = {
        "m_Width": float(ink.width),
        "m_Height": float(ink.height),
        "m_HorizontalBearingX": HANGUL_GLYPH_GAP / 2 if is_hangul else float(left + ink_box[0]),
        "m_HorizontalBearingY": float(-(top + ink_box[1])),
        "m_HorizontalAdvance": float(ink.width) + HANGUL_GLYPH_GAP if is_hangul else advance,
    }
    mask = Image.new("L", (ink.width + PADDING * 2, ink.height + PADDING * 2), 0)
    mask.paste(ink, (PADDING, PADDING))
    return distance_field(mask, PADDING - 1), metrics


def render_android_glyph(
    font: ImageFont.FreeTypeFont, character: str
) -> tuple[Image.Image, dict[str, float]]:
    left, top, right, bottom = glyph_box(font, character)
    width = right - left
    height = bottom - top
    if width <= 0 or height <= 0:
        raise RuntimeError(f"Pretendard does not contain required glyph: {character}")
    source = Image.new("L", (width, height), 0)
    ImageDraw.Draw(source).text((-left, -top), character, font=font, fill=255, anchor="ls")
    is_hangul = 0xAC00 <= ord(character) <= 0xD7A3
    if is_hangul:
        ink_box = source.getbbox()
        if ink_box is None:
            raise RuntimeError(f"Pretendard produced an empty glyph: {character}")
        bitmap = source.crop(ink_box)
        bearing_x = ANDROID_HANGUL_GLYPH_GAP / 2
        bearing_y = -(top + ink_box[1])
        advance = bitmap.width + ANDROID_HANGUL_GLYPH_GAP
    else:
        bitmap = source
        bearing_x = left
        bearing_y = -top
        advance = font.getlength(character)
    mask = Image.new("L", (bitmap.width + ANDROID_PADDING * 2, bitmap.height + ANDROID_PADDING * 2), 0)
    mask.paste(bitmap, (ANDROID_PADDING, ANDROID_PADDING))
    return distance_field(mask, ANDROID_SPREAD), {
        "m_Width": float(bitmap.width),
        "m_Height": float(bitmap.height),
        "m_HorizontalBearingX": float(bearing_x),
        "m_HorizontalBearingY": float(bearing_y),
        "m_HorizontalAdvance": float(advance),
    }


def replace_float(properties: dict, name: str, value: float) -> None:
    floats = properties["m_Floats"]
    for index, (key, _) in enumerate(floats):
        if key == name:
            floats[index] = (key, value)
            return
    floats.append((name, value))


def face_info(font: ImageFont.FreeTypeFont, previous: dict) -> dict:
    ascent, descent = font.getmetrics()
    cap_top = glyph_box(font, "H")[1]
    mean_top = glyph_box(font, "x")[1]
    result = copy.deepcopy(previous)
    result.update(
        {
            "m_FamilyName": "Pretendard",
            "m_StyleName": "Regular",
            "m_PointSize": float(POINT_SIZE),
            "m_Scale": 1.0,
            "m_LineHeight": float(ascent + descent),
            "m_AscentLine": float(ascent),
            "m_CapLine": float(-cap_top),
            "m_MeanLine": float(-mean_top),
            "m_Baseline": 0.0,
            "m_DescentLine": float(-descent),
        }
    )
    scale = POINT_SIZE / 43.0
    for key in (
        "m_SuperscriptOffset",
        "m_SubscriptOffset",
        "m_UnderlineOffset",
        "m_UnderlineThickness",
        "m_StrikethroughOffset",
        "m_StrikethroughThickness",
    ):
        result[key] = float(previous[key]) * scale
    return result


def rebuild_pretendard_font(
    source_asset: Path,
    destination_asset: Path,
    client_data: Path | None,
    font_path: Path = FONT_PATH,
    node: TypeTreeNode | None = None,
    normal_style: float = 0.0,
) -> dict[str, int | float | str]:
    if destination_asset.exists():
        raise RuntimeError(f"refusing to overwrite output: {destination_asset}")
    if not source_asset.is_file() or not font_path.is_file():
        raise RuntimeError("source TMP asset or Pretendard font is missing")

    if node is None:
        if client_data is None:
            raise RuntimeError("client data or a generated TMP type tree is required")
        node = make_font_node(client_data)
    environment = UnityPy.load(str(source_asset))
    font_reader = next(
        reader
        for reader in environment.objects
        if reader.type.name == "MonoBehaviour"
        and str(reader.peek_name()) in (SOURCE_FONT_NAME, FONT_NAME)
    )
    font_data = font_reader.parse_as_dict(node=node, check_read=False)
    atlas_path_id = int(font_data["m_AtlasTextures"][0]["m_PathID"])
    material_path_id = int(font_data["m_Material"]["m_PathID"])
    atlas_reader = next(reader for reader in environment.objects if reader.path_id == atlas_path_id)
    material_reader = next(reader for reader in environment.objects if reader.path_id == material_path_id)

    source_font = ImageFont.truetype(str(font_path), POINT_SIZE)
    codepoints = required_characters()
    glyph_templates = sorted(font_data["m_GlyphTable"], key=lambda entry: int(entry["m_Index"]))
    if len(codepoints) > len(glyph_templates):
        raise RuntimeError("current TMP font does not provide enough glyph records")
    character_template = font_data["m_CharacterTable"][0]
    characters = []
    glyphs = []
    for character, glyph_template in zip(codepoints, glyph_templates):
        glyph = copy.deepcopy(glyph_template)
        entry = copy.deepcopy(character_template)
        entry["m_Unicode"] = ord(character)
        entry["m_GlyphIndex"] = int(glyph["m_Index"])
        entry["m_Scale"] = 1.0
        characters.append(entry)
        glyphs.append(glyph)

    rendered = [render_glyph(source_font, character) for character in codepoints]
    unsupported = [
        character
        for character, (_, metrics) in zip(codepoints, rendered)
        if not metrics["m_Width"] or not metrics["m_Height"]
    ]
    if unsupported:
        raise RuntimeError(f"Pretendard does not contain required glyphs: {''.join(unsupported)}")
    positions = pack_rectangles([image.size for image, _ in rendered], ATLAS_SIZE, ATLAS_SIZE)
    alpha = Image.new("L", (ATLAS_SIZE, ATLAS_SIZE), 0)
    used_rects = []
    new_glyph_table = []
    for character, glyph, (sdf, metrics), (x, top) in zip(characters, glyphs, rendered, positions):
        rect = {
            "m_X": x,
            "m_Y": ATLAS_SIZE - top - sdf.height,
            "m_Width": sdf.width,
            "m_Height": sdf.height,
        }
        alpha.paste(sdf, (x, top))
        glyph["m_Metrics"] = metrics
        glyph["m_GlyphRect"] = rect
        glyph["m_Scale"] = 1.0
        glyph["m_AtlasIndex"] = 0
        new_glyph_table.append(glyph)
        used_rects.append(copy.deepcopy(rect))

    font_data["m_Name"] = FONT_NAME
    font_data["m_FaceInfo"] = face_info(source_font, font_data["m_FaceInfo"])
    font_data["normalSpacingOffset"] = 0.0
    font_data["normalStyle"] = normal_style
    font_data["m_SourceFontFileGUID"] = "6d0af5258997aec7354a6e340fc2325b"
    font_data["m_SourceFontFilePath"] = "Pretendard-Regular.ttf"
    font_data["m_AtlasPopulationMode"] = 0
    font_data["m_GlyphTable"] = new_glyph_table
    font_data["m_CharacterTable"] = characters
    font_data["m_AtlasTextureIndex"] = 0
    font_data["m_IsMultiAtlasTexturesEnabled"] = 0
    font_data["m_AtlasWidth"] = ATLAS_SIZE
    font_data["m_AtlasHeight"] = ATLAS_SIZE
    font_data["m_AtlasPadding"] = PADDING
    font_data["m_AtlasRenderMode"] = RENDER_MODE
    font_data["m_UsedGlyphRects"] = used_rects
    font_data["m_FreeGlyphRects"] = []
    font_data["m_FontFeatureTable"] = {
        "m_MultipleSubstitutionRecords": [],
        "m_LigatureSubstitutionRecords": [],
        "m_GlyphPairAdjustmentRecords": [],
        "m_MarkToBaseAdjustmentRecords": [],
        "m_MarkToMarkAdjustmentRecords": [],
    }
    creation = font_data["m_CreationSettings"]
    creation.update(
        {
            "sourceFontFileName": "Pretendard-Regular.ttf",
            "sourceFontFileGUID": font_data["m_SourceFontFileGUID"],
            "faceIndex": 0,
            "pointSizeSamplingMode": 0,
            "pointSize": POINT_SIZE,
            "padding": PADDING,
            "paddingMode": 0,
            "packingMode": 4,
            "atlasWidth": ATLAS_SIZE,
            "atlasHeight": ATLAS_SIZE,
            "characterSetSelectionMode": 5,
            "characterSequence": ",".join(str(int(entry["m_Unicode"])) for entry in characters),
            "fontStyle": 0,
            "fontStyleModifier": 0.0,
            "renderMode": RENDER_MODE,
            "includeFontFeatures": 0,
        }
    )
    font_reader.save_typetree(font_data, nodes=node)

    atlas = atlas_reader.read()
    atlas.m_Name = ATLAS_NAME
    blank = Image.new("L", alpha.size, 0)
    atlas.image = Image.merge("RGBA", (blank, blank, blank, alpha))
    atlas_reader.save_typetree(atlas)

    material = material_reader.read_typetree()
    material["m_Name"] = MATERIAL_NAME
    properties = material["m_SavedProperties"]
    replace_float(properties, "_GradientScale", float(PADDING + 1))
    replace_float(properties, "_ScaleRatioA", PADDING / (PADDING + 1))
    replace_float(properties, "_ScaleRatioB", 1.0)
    replace_float(properties, "_ScaleRatioC", 0.73125)
    replace_float(properties, "_TextureWidth", float(ATLAS_SIZE))
    replace_float(properties, "_TextureHeight", float(ATLAS_SIZE))
    material_reader.save_typetree(material)

    destination_asset.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="yc-pretendard-font-", dir=destination_asset.parent) as temp:
        environment.save(out_path=temp)
        generated = Path(temp) / source_asset.name
        if not generated.is_file():
            raise RuntimeError(f"UnityPy did not create {source_asset.name}")
        shutil.move(str(generated), destination_asset)
    close_environment(environment)

    hangul = sum(0xAC00 <= int(entry["m_Unicode"]) <= 0xD7A3 for entry in characters)
    return {
        "font": FONT_NAME,
        "characters": len(characters),
        "hangul": hangul,
        "point_size": POINT_SIZE,
        "padding": PADDING,
        "hangul_glyph_gap": HANGUL_GLYPH_GAP,
        "normal_style": normal_style,
        "atlas_path_id": atlas_path_id,
        "material_path_id": material_path_id,
    }


def rebuild_android_pretendard_font(
    source_asset: Path,
    destination_asset: Path,
    node: TypeTreeNode,
    font_path: Path = FONT_PATH,
) -> dict[str, int | float | str]:
    """Replace only glyph data in the current Android CJK fallback font."""
    if destination_asset.exists():
        raise RuntimeError(f"refusing to overwrite output: {destination_asset}")
    if not source_asset.is_file() or not font_path.is_file():
        raise RuntimeError("source Android TMP asset or Pretendard font is missing")

    environment = UnityPy.load(str(source_asset))
    font_reader = next(
        reader
        for reader in environment.objects
        if reader.type.name == "MonoBehaviour" and str(reader.peek_name()) == SOURCE_FONT_NAME
    )
    original_header = font_reader.get_raw_data()[:28]
    font_data = font_reader.parse_as_dict(node=node, check_read=False)
    atlas_path_id = int(font_data["m_AtlasTextures"][0]["m_PathID"])
    material_path_id = int(font_data["m_Material"]["m_PathID"])
    atlas_reader = next(reader for reader in environment.objects if reader.path_id == atlas_path_id)
    material_reader = next(reader for reader in environment.objects if reader.path_id == material_path_id)
    original_names = (
        font_data["m_Name"],
        str(atlas_reader.peek_name()),
        str(material_reader.peek_name()),
    )

    characters = required_characters()
    source_font = ImageFont.truetype(str(font_path), ANDROID_POINT_SIZE)
    rendered = [render_android_glyph(source_font, character) for character in characters]
    character_entries = font_data["m_CharacterTable"]
    glyph_references: dict[int, int] = {}
    for entry in character_entries:
        glyph_index = int(entry["m_GlyphIndex"])
        glyph_references[glyph_index] = glyph_references.get(glyph_index, 0) + 1
    glyphs = copy.deepcopy(font_data["m_GlyphTable"])
    templates = match_glyph_templates(
        [image.size for image, _ in rendered],
        [glyph for glyph in glyphs if glyph_references.get(int(glyph["m_Index"])) == 1],
    )
    selected_indices = {int(glyph["m_Index"]) for glyph in templates}
    source_entries = {
        int(entry["m_GlyphIndex"]): entry
        for entry in character_entries
        if int(entry["m_GlyphIndex"]) in selected_indices
    }
    kept_characters = [
        copy.deepcopy(entry)
        for entry in character_entries
        if int(entry["m_GlyphIndex"]) not in selected_indices
    ]
    glyphs_by_index = {int(glyph["m_Index"]): glyph for glyph in glyphs}
    atlas = atlas_reader.read()
    alpha = atlas.image.getchannel("A")
    new_characters = []
    for character, (sdf, metrics), template in zip(characters, rendered, templates):
        glyph_index = int(template["m_Index"])
        glyph = glyphs_by_index[glyph_index]
        rect = glyph["m_GlyphRect"]
        left = int(rect["m_X"])
        top = int(atlas.m_Height) - int(rect["m_Y"]) - int(rect["m_Height"])
        alpha.paste(0, (left, top, left + int(rect["m_Width"]), top + int(rect["m_Height"])))
        x = left + (int(rect["m_Width"]) - sdf.width) // 2
        top += (int(rect["m_Height"]) - sdf.height) // 2
        alpha.paste(sdf, (x, top))
        glyph["m_Metrics"] = metrics
        glyph["m_Scale"] = 1.0
        entry = copy.deepcopy(source_entries[glyph_index])
        entry["m_Unicode"] = ord(character)
        entry["m_Scale"] = 1.0
        new_characters.append(entry)

    font_data["m_CharacterTable"] = sorted(
        kept_characters + new_characters,
        key=lambda entry: int(entry["m_Unicode"]),
    )
    font_data["m_GlyphTable"] = glyphs
    font_data["normalStyle"] = NORMAL_STYLE
    font_reader.save_typetree(font_data, nodes=node)
    blank = Image.new("L", alpha.size, 0)
    atlas.image = Image.merge("RGBA", (blank, blank, blank, alpha))
    atlas_reader.save_typetree(atlas)

    destination_asset.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="yc-android-pretendard-", dir=destination_asset.parent) as temp:
        environment.save(out_path=temp)
        generated = Path(temp) / source_asset.name
        if not generated.is_file():
            raise RuntimeError(f"UnityPy did not create {source_asset.name}")
        shutil.move(str(generated), destination_asset)

    output = UnityPy.load(str(destination_asset))
    output_font = next(reader for reader in output.objects if reader.path_id == font_reader.path_id)
    if output_font.get_raw_data()[:28] != original_header:
        raise RuntimeError("Android font MonoBehaviour header changed")
    output_names = (
        str(output_font.peek_name()),
        str(next(reader for reader in output.objects if reader.path_id == atlas_path_id).peek_name()),
        str(next(reader for reader in output.objects if reader.path_id == material_path_id).peek_name()),
    )
    if output_names != original_names:
        raise RuntimeError(f"Android font object names changed: {output_names}")
    return {
        "font": original_names[0],
        "characters": len(font_data["m_CharacterTable"]),
        "korean_characters": len(characters),
        "hangul": sum(0xAC00 <= ord(character) <= 0xD7A3 for character in characters),
        "point_size": ANDROID_POINT_SIZE,
        "hangul_glyph_gap": ANDROID_HANGUL_GLYPH_GAP,
        "normal_style": NORMAL_STYLE,
        "font_path_id": font_reader.path_id,
        "atlas_path_id": atlas_path_id,
        "material_path_id": material_path_id,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_asset", type=Path)
    parser.add_argument("destination_asset", type=Path)
    parser.add_argument("client_data", type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    print(rebuild_pretendard_font(args.source_asset, args.destination_asset, args.client_data))


if __name__ == "__main__":
    main()
