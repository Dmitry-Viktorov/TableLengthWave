import argparse
import csv
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Заменяет блок <TableLengthWave> в XML-файле .rsp из CSV.")
    parser.add_argument("--xml", "-x", required=True, help="Путь к исходному XML/.rsp файлу.")
    parser.add_argument("--csv", "-c", required=True, help="Путь к CSV файлу с данными длин волн.")
    parser.add_argument("--output", "-o", help="Путь для сохранения результата. Если не указан, перезаписывает исходный файл.")
    parser.add_argument("--backup", action="store_true", help="Создать резервную копию оригинального XML файла.")
    parser.add_argument("--encoding", default="cp1251", help="Кодировка сохранения (по умолчанию: cp1251).")
    return parser.parse_args()


def normalize_header(header: str) -> str:
    normalized = header.strip()
    normalized_lower = normalized.lower()
    if normalized_lower in {"channel", "channelnumber", "channel_number", "chan"}:
        return "ChannelNumber"
    if normalized_lower in {"wavelen", "wavelength", "wave_len", "wave length", "wl"}:
        return "WaveLen"
    if normalized_lower in {"wavedelta", "wave_delta", "delta", "bandwidth", "width"}:
        return "WaveDelta"
    if normalized_lower in {"a", "columna", "column_a"}:
        return "A"
    if normalized_lower in {"b", "columnb", "column_b"}:
        return "B"
    if normalized_lower in {"c", "columnc", "column_c"}:
        return "C"
    return normalized


def detect_csv_dialect(sample: str) -> csv.Dialect:
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;|\t")
    except csv.Error:
        return csv.excel


def is_int(value: str) -> bool:
    try:
        int(value)
        return True
    except ValueError:
        return False


def is_float(value: str) -> bool:
    try:
        float(value)
        return True
    except ValueError:
        return False


def analyze_column(values: list[str]) -> dict[str, float]:
    numeric = [v for v in values if is_float(v)]
    ints = [int(v) for v in values if is_int(v)]
    floats = [float(v) for v in numeric if not is_int(v)] + [float(v) for v in values if is_int(v)]
    result = {
        "count": len(values),
        "int_count": len(ints),
        "float_count": len(numeric),
        "unique_count": len(set(values)),
        "min": min(floats) if floats else 0.0,
        "max": max(floats) if floats else 0.0,
    }
    return result


def infer_header_roles(headers: list[str], rows: list[dict[str, str]]) -> list[str]:
    if any(header in {"ChannelNumber", "WaveLen", "WaveDelta"} for header in headers):
        return headers

    if not rows:
        return headers

    candidates: dict[str, dict[str, float]] = {}
    for header in headers:
        values = [row[header] for row in rows if row.get(header)]
        candidates[header] = analyze_column(values)

    mapped: dict[str, str] = {}
    remaining = set(headers)

    def choose_best(score_fn) -> str | None:
        best = None
        best_score = -1.0
        for header in list(remaining):
            score = score_fn(candidates[header])
            if score > best_score:
                best_score = score
                best = header
        return best if best_score > 0 else None

    def score_wavelength(stats: dict[str, float]) -> float:
        if stats["count"] == 0:
            return 0.0
        if stats["min"] >= 200 and stats["max"] <= 1200:
            return 10.0
        if stats["min"] >= 100 and stats["max"] <= 2000:
            return 5.0
        return 0.0

    def score_channel(stats: dict[str, float]) -> float:
        if stats["count"] == 0:
            return 0.0
        if stats["int_count"] >= stats["count"] * 0.9 and stats["unique_count"] >= stats["count"] * 0.8:
            return 10.0
        return 0.0

    def score_delta(stats: dict[str, float]) -> float:
        if stats["count"] == 0:
            return 0.0
        if stats["min"] >= 0 and stats["max"] <= 100:
            return 8.0
        if stats["min"] >= 0 and stats["max"] <= 200:
            return 4.0
        return 0.0

    wave_header = choose_best(score_wavelength)
    if wave_header:
        mapped[wave_header] = "WaveLen"
        remaining.discard(wave_header)

    channel_header = choose_best(score_channel)
    if channel_header:
        mapped[channel_header] = "ChannelNumber"
        remaining.discard(channel_header)

    delta_header = choose_best("WaveDelta", score_delta)
    if delta_header:
        mapped[delta_header] = "WaveDelta"
        remaining.discard(delta_header)

    for header in list(remaining):
        if "WaveLen" not in mapped.values():
            mapped[header] = "WaveLen"
        elif "ChannelNumber" not in mapped.values():
            mapped[header] = "ChannelNumber"
        else:
            mapped[header] = "WaveDelta"
        remaining.discard(header)

    return [mapped.get(header, header) for header in headers]


def looks_like_header_row(values: list[str]) -> bool:
    if not values:
        return False
    return any(not is_float(v) for v in values)


def make_default_headers(count: int) -> list[str]:
    result = []
    for i in range(count):
        if i < 26:
            result.append(chr(ord("A") + i))
        else:
            result.append(f"X{i + 1}")
    return result


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        dialect = detect_csv_dialect(sample)
        reader = csv.reader(f, dialect=dialect, skipinitialspace=True)
        first_row = next(reader, [])
        f.seek(0)

        if looks_like_header_row(first_row):
            reader = csv.DictReader(f, dialect=dialect, skipinitialspace=True)
            if reader.fieldnames is None:
                raise ValueError("CSV file must contain a header row.")
            headers = [h.strip() for h in reader.fieldnames if h is not None]
        else:
            default_headers = make_default_headers(len(first_row))
            reader = csv.DictReader(f, fieldnames=default_headers, dialect=dialect, skipinitialspace=True)
            headers = default_headers

        normalized_headers = [normalize_header(h) for h in headers]

        rows: list[dict[str, str]] = []
        for row in reader:
            normalized_row: dict[str, str] = {}
            for original, normalized in zip(headers, normalized_headers):
                normalized_row[normalized] = (row.get(original, "") or "").strip()
            if not any(normalized_row.values()):
                continue
            rows.append(normalized_row)

    final_headers = infer_header_roles(normalized_headers, rows)
    if "WaveLen" not in final_headers:
        raise ValueError("CSV header must contain a WaveLen column or a column with wavelength values.")

    header_mapping = dict(zip(normalized_headers, final_headers))
    remapped_rows: list[dict[str, str]] = []
    for row in rows:
        mapped_row: dict[str, str] = {}
        for original_header, final_header in header_mapping.items():
            mapped_row[final_header] = row.get(original_header, "")
        remapped_rows.append(mapped_row)

    return final_headers, remapped_rows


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
