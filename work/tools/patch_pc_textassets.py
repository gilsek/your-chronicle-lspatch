#!/usr/bin/env python3
"""Port official v1.006 translations and TMP font into a current PC/Mac Data directory.

Rows are matched by stable table keys and normalized source-language content.
The target client's rows, headers, object IDs, and non-localized fields remain authoritative.
"""

from __future__ import annotations

import argparse
import base64
import csv
import re
import shutil
from collections import defaultdict
from dataclasses import dataclass
from io import StringIO
from pathlib import Path

import UnityPy

TOOLS = Path(__file__).resolve().parent
WORKSPACE = TOOLS.parents[1]
DEFAULT_OVERRIDES = WORKSPACE / "work/translation/mac_2.7.14_overrides.csv"
ASSET_NAMES = ("resources.assets", "sharedassets0.assets", "sharedassets1.assets")
TABLE_NAMES = {
    "UniqueEquipmentNameList",
    "YC_AnnounceSection",
    "YC_HelpSection",
    "backers",
    "yc_version_list",
}
FONT_NAME = "NotoSansSC-Light SDF"
ATLAS_NAME = "NotoSansSC-Light SDF Atlas"
MONOBEHAVIOUR_HEADER_SIZE = 28
# Keep the translated local table newer than any server-side revision so it
# cannot be replaced at runtime.
BACKERS_LOCAL_VERSION = 2_147_483_647

import sys

sys.path.insert(0, str(TOOLS))
from build_multilang_translation_csv import clean_header, language_groups  # noqa: E402


@dataclass
class Table:
    name: str
    rows: list[list[str]]
    xor_key: bytes | None
    reader: object


def text(value: object) -> str:
    return value if isinstance(value, str) else bytes(value).decode("utf-8-sig")


def decode_text_asset(name: str, script: str) -> tuple[str, bytes | None]:
    if not name.startswith("[Translation]"):
        return script.lstrip("\ufeff"), None
    encoded = base64.b64decode(script.encode("ascii"), validate=True)
    header = b"id,US na"
    if len(encoded) < len(header):
        raise RuntimeError(f"encoded TextAsset is too short: {name}")
    key = bytes(encoded[index] ^ value for index, value in enumerate(header))
    plain = bytes(value ^ key[index % len(key)] for index, value in enumerate(encoded))
    return plain.decode("utf-8-sig"), key


def encode_text_asset(plain: str, key: bytes | None) -> str:
    if key is None:
        return plain
    raw = plain.encode("utf-8")
    encoded = bytes(value ^ key[index % len(key)] for index, value in enumerate(raw))
    return base64.b64encode(encoded).decode("ascii")


def normalized(value: str) -> str:
    return re.sub(r"\s+", "", value)


def row_value(row: list[str], headers: list[str], header: str | None) -> str:
    if not header or header not in headers:
        return ""
    index = headers.index(header)
    return row[index] if index < len(row) else ""


def identity_header(headers: list[str]) -> str | None:
    for header in headers:
        value = clean_header(header).lower()
        if value in {"id", "version"} or value.startswith("id("):
            return header
    return None


def row_signature(row: list[str], headers: list[str], groups: dict[str, dict[str, str]]) -> tuple[str, ...]:
    return tuple(
        normalized(row_value(row, headers, group.get(language)))
        for field, group in sorted(groups.items())
        for language in ("en", "ja")
    )


def translated_values(row: list[str], headers: list[str], groups: dict[str, dict[str, str]]) -> tuple[str, ...]:
    return tuple(row_value(row, headers, groups[field].get("zh")) for field in sorted(groups))


def load_overrides(path: Path) -> dict[tuple[str, str, str, str], str]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    result = {
        (row["asset"], row["id"], row["field"], normalized(row.get("match_en") or "")): row["ko"]
        for row in rows
    }
    if len(result) != len(rows):
        raise RuntimeError("duplicate translation override key")
    return result


def load_tables(root: Path) -> tuple[dict[str, Table], dict[str, UnityPy.Environment]]:
    tables: dict[str, Table] = {}
    environments: dict[str, UnityPy.Environment] = {}
    for asset_name in ASSET_NAMES:
        source = root / asset_name
        if not source.is_file():
            raise RuntimeError(f"required asset not found: {source}")
        environment = UnityPy.load(str(source))
        environments[asset_name] = environment
        for reader in environment.objects:
            if reader.type.name != "TextAsset":
                continue
            name = str(reader.peek_name())
            if not (name.startswith("[Translation]") or name in TABLE_NAMES):
                continue
            plain, key = decode_text_asset(name, text(reader.read().m_Script))
            tables[name] = Table(name, list(csv.reader(StringIO(plain, newline=""))), key, reader)
    return tables, environments


def select_source_row(
    name: str,
    identity: str,
    target: list[str],
    source_rows: list[list[str]],
    source_headers: list[str],
    target_headers: list[str],
    groups: dict[str, dict[str, str]],
) -> list[str] | None:
    if not source_rows:
        return None
    if len(source_rows) == 1:
        return source_rows[0]
    signature = row_signature(target, target_headers, groups)
    matches = [row for row in source_rows if row_signature(row, source_headers, groups) == signature]
    if len(matches) == 1:
        return matches[0]
    if matches and len({translated_values(row, source_headers, groups) for row in matches}) == 1:
        return matches[0]
    if len({translated_values(row, source_headers, groups) for row in source_rows}) == 1:
        return source_rows[0]
    raise RuntimeError(f"ambiguous source row: {name}:{identity}")


def translate_table(
    source: Table,
    target: Table,
    overrides: dict[tuple[str, ...], str],
    used_overrides: set[tuple[str, ...]],
) -> tuple[int, int]:
    source_headers, target_headers = source.rows[0], target.rows[0]
    source_groups, _ = language_groups(source_headers)
    target_groups, _ = language_groups(target_headers)
    if set(source_groups) != set(target_groups):
        raise RuntimeError(f"language fields changed: {target.name}")
    source_key = identity_header(source_headers)
    target_key = identity_header(target_headers)
    if bool(source_key) != bool(target_key):
        raise RuntimeError(f"identity schema changed: {target.name}")

    by_identity: dict[str, list[list[str]]] = defaultdict(list)
    if source_key:
        for row in source.rows[1:]:
            by_identity[row_value(row, source_headers, source_key)].append(row)

    changed = new_rows = 0
    for row in target.rows[1:]:
        identity = row_value(row, target_headers, target_key) if target_key else ""
        candidates = by_identity.get(identity, []) if target_key else source.rows[1:]
        source_row = select_source_row(
            target.name, identity, row, candidates, source_headers, target_headers, target_groups
        )
        if source_row is None:
            new_rows += 1
        for field, group in target_groups.items():
            target_header = group.get("zh")
            if not target_header:
                raise RuntimeError(f"Korean target column missing: {target.name}:{field}")
            current_en = row_value(row, target_headers, group.get("en"))
            current_ja = row_value(row, target_headers, group.get("ja"))
            contextual_key = (target.name, identity, field, normalized(current_en))
            generic_key = (target.name, identity, field, "")
            legacy_key = (target.name, identity, field)
            override_key = next(
                (key for key in (contextual_key, generic_key, legacy_key) if key in overrides),
                generic_key,
            )
            override = overrides.get(override_key)
            if source_row is None:
                if not (current_en or current_ja):
                    continue
                if override is None:
                    raise RuntimeError(f"untranslated current row: {target.name}:{identity}:{field}")
                value = override
            else:
                source_en = row_value(source_row, source_headers, source_groups[field].get("en"))
                if normalized(source_en) != normalized(current_en) and override is None:
                    raise RuntimeError(f"changed source text needs review: {target.name}:{identity}:{field}")
                value = override if override is not None else row_value(
                    source_row, source_headers, source_groups[field].get("zh")
                )
            if override is not None:
                used_overrides.add(override_key)
            index = target_headers.index(target_header)
            while len(row) <= index:
                row.append("")
            if row[index] != value:
                row[index] = value
                changed += 1

            if target.name == "backers" and field in {"UpgradeName", "UpgradeDescription"}:
                english = group.get("en")
                if english:
                    english_index = target_headers.index(english)
                    while len(row) <= english_index:
                        row.append("")
                    row[english_index] = value

    if target.name == "backers":
        current = int(target.rows[0][0])
        target.rows[0][0] = str(max(current, BACKERS_LOCAL_VERSION))
    return changed, new_rows


def save_table(table: Table) -> None:
    output = StringIO()
    csv.writer(output, lineterminator="\n").writerows(table.rows)
    asset = table.reader.read()
    asset.m_Script = encode_text_asset(output.getvalue(), table.xor_key)
    asset.save()


def translate_new_table(
    target: Table,
    overrides: dict[tuple[str, ...], str],
    used_overrides: set[tuple[str, ...]],
) -> tuple[int, int]:
    """Translate a newly added table only when every populated field is reviewed."""
    headers = target.rows[0]
    groups, _ = language_groups(headers)
    identity_key = identity_header(headers)
    if not identity_key:
        raise RuntimeError(f"new table has no identity column: {target.name}")

    changed = 0
    for row in target.rows[1:]:
        identity = row_value(row, headers, identity_key)
        for field, group in groups.items():
            target_header = group.get("zh")
            if not target_header:
                raise RuntimeError(f"Korean target column missing: {target.name}:{field}")
            current_en = row_value(row, headers, group.get("en"))
            current_ja = row_value(row, headers, group.get("ja"))
            if not (current_en or current_ja):
                continue
            contextual_key = (target.name, identity, field, normalized(current_en))
            generic_key = (target.name, identity, field, "")
            legacy_key = (target.name, identity, field)
            override_key = next(
                (key for key in (contextual_key, generic_key, legacy_key) if key in overrides),
                None,
            )
            if override_key is None:
                raise RuntimeError(f"new table field needs review: {target.name}:{identity}:{field}")
            value = overrides[override_key]
            used_overrides.add(override_key)
            index = headers.index(target_header)
            while len(row) <= index:
                row.append("")
            if row[index] != value:
                row[index] = value
                changed += 1
    return changed, len(target.rows) - 1


def unique_object(environment: UnityPy.Environment, type_name: str, name: str):
    matches = [
        reader
        for reader in environment.objects
        if reader.type.name == type_name and str(reader.peek_name()) == name
    ]
    if len(matches) != 1:
        raise RuntimeError(f"expected one {type_name} {name!r}, found {len(matches)}")
    return matches[0]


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


def port_mono_payload(source_raw: bytes, target_raw: bytes) -> bytes:
    if min(len(source_raw), len(target_raw)) < MONOBEHAVIOUR_HEADER_SIZE:
        raise RuntimeError("font MonoBehaviour payload is too short")
    return target_raw[:MONOBEHAVIOUR_HEADER_SIZE] + source_raw[MONOBEHAVIOUR_HEADER_SIZE:]


def port_font(source: UnityPy.Environment, target: UnityPy.Environment) -> dict[str, int]:
    source_font = unique_object(source, "MonoBehaviour", FONT_NAME)
    target_font = unique_object(target, "MonoBehaviour", FONT_NAME)
    source_atlas = unique_object(source, "Texture2D", ATLAS_NAME)
    target_atlas = unique_object(target, "Texture2D", ATLAS_NAME)
    if source_atlas.path_id != target_atlas.path_id:
        raise RuntimeError("font atlas reference changed; refusing raw font payload port")
    source_raw = source_font.get_raw_data()
    target_raw = target_font.get_raw_data()
    if source_font.serialized_type.old_type_hash != target_font.serialized_type.old_type_hash:
        raise RuntimeError("font MonoBehaviour layout changed")
    if source_font.path_id.to_bytes(8, "little", signed=True) in source_raw:
        raise RuntimeError("source font payload contains a stale self reference")
    target_font.set_raw_data(port_mono_payload(source_raw, target_raw))
    atlas = target_atlas.read()
    atlas.image = source_atlas.read().image
    atlas.save()
    return {
        "source_font_path_id": source_font.path_id,
        "target_font_path_id": target_font.path_id,
        "atlas_path_id": target_atlas.path_id,
        "font_payload_bytes": len(source_raw),
    }


def port_assets(
    source_root: Path,
    target_root: Path,
    output_root: Path,
    overrides_path: Path,
    *,
    port_source_font: bool = True,
) -> dict:
    if output_root.exists():
        raise RuntimeError(f"refusing to overwrite output: {output_root}")
    overrides = load_overrides(overrides_path)
    source_tables, source_environments = load_tables(source_root)
    target_tables, target_environments = load_tables(target_root)
    if set(source_tables) - set(target_tables):
        raise RuntimeError(f"source tables missing from target: {sorted(set(source_tables) - set(target_tables))}")

    used_overrides: set[tuple[str, ...]] = set()
    changed = new_rows = 0
    for name, target in sorted(target_tables.items()):
        source = source_tables.get(name)
        if source is None:
            table_changed, table_new = translate_new_table(target, overrides, used_overrides)
        else:
            table_changed, table_new = translate_table(source, target, overrides, used_overrides)
        changed += table_changed
        new_rows += table_new
        save_table(target)
    unused = set(overrides) - used_overrides
    if unused:
        raise RuntimeError(f"unused translation overrides: {sorted(unused)}")

    font = (
        port_font(source_environments["sharedassets0.assets"], target_environments["sharedassets0.assets"])
        if port_source_font
        else None
    )
    output_root.mkdir(parents=True)
    for asset_name, environment in target_environments.items():
        environment.save(out_path=str(output_root))
        if not (output_root / asset_name).is_file():
            raise RuntimeError(f"patched asset was not written: {asset_name}")
        sidecar = target_root / f"{asset_name}.resS"
        if sidecar.is_file():
            shutil.copy2(sidecar, output_root / sidecar.name)
    for environment in (*source_environments.values(), *target_environments.values()):
        close_environment(environment)
    return {"translated_fields": changed, "new_rows": new_rows, "font": font}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_root", type=Path, help="official v1.006 Data directory")
    parser.add_argument("target_root", type=Path, help="clean current Steam Data directory")
    parser.add_argument("output_root", type=Path)
    parser.add_argument("--overrides", type=Path, default=DEFAULT_OVERRIDES)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    stats = port_assets(args.source_root, args.target_root, args.output_root, args.overrides)
    print(f"translated fields: {stats['translated_fields']}")
    print(f"current-only rows: {stats['new_rows']}")
    print(f"font path: {stats['font']['source_font_path_id']} -> {stats['font']['target_font_path_id']}")
    print(f"output: {args.output_root}")


if __name__ == "__main__":
    main()
