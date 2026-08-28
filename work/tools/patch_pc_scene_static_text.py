#!/usr/bin/env python3
"""Safely apply the existing Korean fixed-label map to PC scene TextMeshPro text."""

from __future__ import annotations

import ast
import base64
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

import UnityPy

from patch_pc_textassets import close_environment


TOOLS = Path(__file__).resolve().parent
WORKSPACE = TOOLS.parents[1]
ASSET_TOOL = TOOLS / "pc_scene_labels_assets_tools" / "pc_scene_labels_assets_tools.csproj"
ASSET_FILES = ("level0", "level1", "sharedassets0.assets", "sharedassets1.assets")

# These labels need the short form only on their named status-header objects.
# Object names survive client updates; serialized path IDs do not.
SPECIAL_LABELS = {
    ("[Text]Def(TMP)", "PDEF"): "물·방",
    ("[Text]Def(TMP)", "물리 방어"): "물·방",
    ("[Text]Matk(TMP)", "MATK"): "마·공",
    ("[Text]Matk(TMP)", "마법 공격"): "마·공",
    ("[Text]Atk(TMP)", "PATK"): "물·공",
    ("[Text]Atk(TMP)", "물리 공격"): "물·공",
    ("[Text]Mdef(TMP)", "MDEF"): "마·방",
    ("[Text]Mdef(TMP)", "마법 방어"): "마·방",
}


def load_fixed_labels() -> dict[str, str]:
    source = (TOOLS / "patch_level_scene_text.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "KO" for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise RuntimeError("KO mapping not found")


def current_m_text(reader) -> str | None:
    raw = reader.get_raw_data()
    if len(raw) < 92:
        return None
    length = struct.unpack_from("<I", raw, 88)[0]
    end = 92 + length
    if length <= 0 or length > 4096 or end > len(raw):
        return None
    try:
        return raw[92:end].decode("utf-8")
    except UnicodeDecodeError:
        return None


def game_object_path_id(reader) -> int | None:
    raw = reader.get_raw_data()
    if len(raw) < 12:
        return None
    return struct.unpack_from("<q", raw, 4)[0]


def manifest_for(source: Path, labels: dict[str, str], destination: Path) -> int:
    environment = UnityPy.load(str(source))
    game_objects = {
        reader.path_id: str(reader.peek_name())
        for reader in environment.objects
        if reader.type.name == "GameObject"
    }
    changes: list[str] = []
    for reader in environment.objects:
        if reader.type.name != "MonoBehaviour":
            continue
        current = current_m_text(reader)
        object_name = game_objects.get(game_object_path_id(reader), "")
        replacement = SPECIAL_LABELS.get((object_name, current), labels.get(current))
        if replacement is None or replacement == current:
            continue
        encode = lambda value: base64.b64encode(value.encode("utf-8")).decode("ascii")
        changes.append(f"{reader.path_id}\t{encode(current)}\t{encode(replacement)}")
    destination.write_text("\n".join(changes) + ("\n" if changes else ""), encoding="ascii")
    close_environment(environment)
    return len(changes)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("input_root", type=Path)
    parser.add_argument("output_root", type=Path)
    args = parser.parse_args()
    if not args.input_root.is_dir():
        raise SystemExit(f"PC data directory not found: {args.input_root}")
    if args.output_root.exists():
        raise SystemExit(f"refusing to overwrite output: {args.output_root}")
    args.output_root.mkdir(parents=True)

    labels = load_fixed_labels()
    with tempfile.TemporaryDirectory(prefix="pc-static-labels-") as manifest_root:
        manifest_root = Path(manifest_root)
        for asset_name in ASSET_FILES:
            source = args.input_root / asset_name
            output = args.output_root / asset_name
            manifest = manifest_root / f"{asset_name}.tsv"
            changed = manifest_for(source, labels, manifest)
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
                        str(output),
                        "manifest",
                        str(manifest),
                    ],
                    check=True,
                )
            else:
                shutil.copy2(source, output)
            for sidecar in args.input_root.glob(f"{asset_name}.resS"):
                shutil.copy2(sidecar, args.output_root / sidecar.name)
            print(f"patched {asset_name}: {changed} fixed labels")


if __name__ == "__main__":
    main()
