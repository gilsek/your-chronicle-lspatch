#!/usr/bin/env python3
"""Build a patch from a clean current Windows Steam Data directory."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from build_mac_v1006_port import build as build_desktop
from rebuild_pretendard_tmp_font import make_windows_font_node


WORKSPACE = Path(__file__).resolve().parents[2]
SOURCE_MANIFEST = WORKSPACE / "work/translation/windows_2.7.16_source.json"
OVERRIDES = WORKSPACE / "work/translation/mac_2.7.16_overrides.csv"


def build(
    release_zip: Path,
    current_data: Path,
    output: Path,
    manifest: Path = SOURCE_MANIFEST,
    overrides: Path = OVERRIDES,
) -> dict:
    if not manifest.is_file():
        raise RuntimeError(
            f"Windows source manifest not found: {manifest}. "
            "Run capture_pc_source_manifest.py on a clean Windows client first."
        )
    return build_desktop(
        release_zip,
        current_data,
        output,
        manifest_path=manifest,
        overrides_path=overrides,
        platform="windows",
        node=make_windows_font_node(current_data),
        port_source_font=False,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release_zip", type=Path, help="official v1.006 translation donor ZIP")
    parser.add_argument("current_data", type=Path, help="clean YourChronicle_Data directory")
    parser.add_argument("output", type=Path)
    parser.add_argument("--manifest", type=Path, default=SOURCE_MANIFEST)
    parser.add_argument("--overrides", type=Path, default=OVERRIDES)
    args = parser.parse_args()
    print(
        json.dumps(
            build(args.release_zip, args.current_data, args.output, args.manifest, args.overrides),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
