#!/usr/bin/env python3
"""Update the <TableLengthWave> block in XML .rsp metadata from CSV."""

import argparse
import csv
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Replace the <TableLengthWave> block in an XML .rsp file using CSV data.")
    parser.add_argument("--xml", "-x", required=True, help="Path to source XML/.rsp file.")
    parser.add_argument("--csv", "-c", required=True, help="Path to CSV file with WaveLength data.")
    parser.add_argument("--output", "-o", help="Output XML file path. If omitted, overwrites the source file.")
    parser.add_argument("--backup", action="store_true", help="Keep a backup copy of the original XML file.")
    parser.add_argument("--encoding", default="cp1251", help="Output encoding (default: cp1251).")
    return parser.parse_args()


def normalize_header(header: str) -> str:
    normalized = header.strip()
    normalized_lower = normalized.lower()
    if normalized_lower in {"a", "columna", "column_a", "channel", "channelnumber", "channel_number", "chan"}:
        return "ChannelNumber"
    if normalized_lower in {"b", "columnb", "column_b", "wavelen", "wave_len", "wavelength", "wave length", "wl"}:
        return "WaveLen"
    if normalized_lower in {"c", "columnc", "column_c", "wavedelta", "wave_delta", "delta", "bandwidth", "width"}:
        return "WaveDelta"
    return normalized


def detect_csv_dialect(sample: str) -> csv.Dialect:
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;|\t")
    except csv.Error:
        return csv.excel


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        dialect = detect_csv_dialect(sample)
        reader = csv.DictReader(f, dialect=dialect, skipinitialspace=True)
        if reader.fieldnames is None:
            raise ValueError("CSV file must contain a header row.")
        headers = [h.strip() for h in reader.fieldnames if h is not None]
        normalized_headers = [normalize_header(h) for h in headers]
        if "WaveLen" not in normalized_headers:
            raise ValueError("CSV header must contain a WaveLen column.")

        rows: list[dict[str, str]] = []
        for row in reader:
            normalized_row: dict[str, str] = {}
            for original, normalized in zip(headers, normalized_headers):
                normalized_row[normalized] = (row[original] or "").strip()
            if not any(normalized_row.values()):
                continue
            rows.append(normalized_row)
    return normalized_headers, rows


def build_wavelength_element(row: dict[str, str], headers: list[str], index: int) -> ET.Element:
    element = ET.Element("WaveLength")
    has_channel = False

    for header in headers:
        value = row.get(header, "")
        if not value:
            continue
        tag = normalize_header(header)
        if tag == "ChannelNumber":
            has_channel = True
        child = ET.SubElement(element, tag)
        child.text = value

    if not has_channel:
        channel = ET.SubElement(element, "ChannelNumber")
        channel.text = str(index + 1)
    return element


def find_table_parent(root: ET.Element) -> tuple[ET.Element | None, ET.Element | None]:
    for parent in root.iter():
        for child in list(parent):
            if child.tag == "TableLengthWave":
                return parent, child
    return None, None


def replace_block(tree: ET.ElementTree, rows: list[dict[str, str]], headers: list[str]) -> None:
    root = tree.getroot()
    parent, old_block = find_table_parent(root)
    if old_block is None:
        parent = root.find(".//Data_Strip")
        if parent is None:
            parent = root

    new_block = ET.Element("TableLengthWave")
    for idx, row in enumerate(rows):
        new_block.append(build_wavelength_element(row, headers, idx))

    if old_block is not None and parent is not None:
        index = list(parent).index(old_block)
        parent.remove(old_block)
        parent.insert(index, new_block)
    elif parent is not None:
        parent.append(new_block)
    else:
        raise RuntimeError("Unable to locate insertion point for <TableLengthWave>.")


def main() -> int:
    args = parse_args()
    xml_path = Path(args.xml)
    csv_path = Path(args.csv)
    output_path = Path(args.output) if args.output else xml_path

    if not xml_path.exists():
        print(f"Error: XML file not found: {xml_path}")
        return 1
    if not csv_path.exists():
        print(f"Error: CSV file not found: {csv_path}")
        return 1

    headers, rows = read_csv(csv_path)
    if not rows:
        print("Error: CSV does not contain any data rows.")
        return 1

    tree = ET.parse(xml_path)
    replace_block(tree, rows, headers)
    ET.indent(tree, space="  ")

    if args.backup:
        backup_path = xml_path.with_suffix(xml_path.suffix + ".bak")
        shutil.copy2(xml_path, backup_path)
        print(f"Backup saved to: {backup_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(output_path, encoding=args.encoding, xml_declaration=True)

    print(f"Updated <TableLengthWave> in: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
