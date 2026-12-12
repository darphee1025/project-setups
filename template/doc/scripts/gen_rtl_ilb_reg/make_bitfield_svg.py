#!/usr/bin/env python3
"""Generate project register SVGs with one 8-bit row per display line.

The register width is inferred from the highest field bit unless ``width`` is
present in the JSON spec. Eight-bit registers retain the existing 912x112
layout. Sixteen-bit registers use two 912-pixel rows so Typora/PDF output stays
readable instead of clipping bits 15:8 or creating an excessively wide page.
"""

import json
import math
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape


ROW_BITS = 8
BIT_W = 114
WIDTH = ROW_BITS * BIT_W
ROW_HEIGHT = 112
ROW_GAP = 12
LEFT = 0.5
BOX_TOP = 20.5
BOX_H = 54


def slug(value):
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "_", value)
    return value.strip("_") or "register"


def text(x, y, body, size, weight="400", anchor="middle"):
    return (
        f'<text x="{x:g}" y="{y:g}" text-anchor="{anchor}" '
        'font-family="Arial, Helvetica, sans-serif" '
        f'font-size="{size}" font-weight="{weight}" fill="#000000">'
        f"{escape(str(body))}</text>"
    )


def split_label(label, width):
    label = str(label)
    max_chars = 12 if width <= BIT_W else 18
    if len(label) <= max_chars:
        return [label]
    match = re.match(r"(.+?)(\d+)$", label)
    if match and len(match.group(1)) <= max_chars:
        return [match.group(1), match.group(2)]
    pieces = label.split("_")
    lines = []
    current = ""
    for piece in pieces:
        candidate = piece if not current else f"{current}_{piece}"
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = piece
    if current:
        lines.append(current)
    if len(lines) > 3:
        return [lines[0], "_".join(lines[1:-1]), lines[-1]]
    return lines or [label]


def label_font_size(lines, width):
    longest = max(len(line) for line in lines)
    if width <= BIT_W:
        if longest > 16 or len(lines) >= 3:
            return 10
        if longest > 12 or len(lines) == 2:
            return 11
        return 13
    if longest > 20:
        return 12
    return 14


def validate_and_width(spec):
    fields = spec.get("fields", [])
    if not fields:
        raise ValueError("fields must not be empty")
    inferred_width = max(int(field["msb"]) for field in fields) + 1
    width = int(spec.get("width", inferred_width))
    if width <= 0 or width % ROW_BITS:
        raise ValueError("register width must be a positive multiple of 8")

    owners = {}
    for field in fields:
        msb = int(field["msb"])
        lsb = int(field["lsb"])
        if not (0 <= lsb <= msb < width):
            raise ValueError(f"field {field['label']} range {msb}:{lsb} exceeds width {width}")
        for bit in range(lsb, msb + 1):
            if bit in owners:
                raise ValueError(
                    f"field overlap at bit {bit}: {owners[bit]} and {field['label']}"
                )
            owners[bit] = field["label"]
    missing = [bit for bit in range(width) if bit not in owners]
    if missing:
        raise ValueError(f"uncovered register bits: {missing}")
    return width


def row_fragments(fields, row_high, row_low):
    fragments = []
    for field in fields:
        msb = min(int(field["msb"]), row_high)
        lsb = max(int(field["lsb"]), row_low)
        if lsb <= msb:
            fragments.append((field, msb, lsb))
    return fragments


def x_for_bit_center(bit, row_high):
    return (row_high - bit) * BIT_W + BIT_W / 2


def x_for_range(msb, lsb, row_high):
    left = (row_high - msb) * BIT_W
    right = (row_high - lsb + 1) * BIT_W
    return left, right, (left + right) / 2


def generate(spec):
    fields = spec["fields"]
    register_width = validate_and_width(spec)
    row_count = math.ceil(register_width / ROW_BITS)
    height = row_count * ROW_HEIGHT + (row_count - 1) * ROW_GAP
    parts = [
        f'<svg width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" '
        'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="register bit field">',
        f'<rect x="0" y="0" width="{WIDTH}" height="{height}" fill="#ffffff"/>',
    ]

    for row_index in range(row_count):
        row_y = row_index * (ROW_HEIGHT + ROW_GAP)
        row_high = register_width - 1 - row_index * ROW_BITS
        row_low = row_high - ROW_BITS + 1
        fragments = row_fragments(fields, row_high, row_low)

        for bit in range(row_high, row_low - 1, -1):
            parts.append(text(x_for_bit_center(bit, row_high), row_y + 12, bit, 12, "400"))

        parts.append(
            f'<rect x="{LEFT}" y="{row_y + BOX_TOP}" width="{WIDTH - 1}" height="{BOX_H}" '
            'fill="#ffffff" stroke="#555555" stroke-width="0.8"/>'
        )

        boundaries = sorted({lsb for _, _, lsb in fragments if lsb > row_low}, reverse=True)
        for boundary_lsb in boundaries:
            x = (row_high - boundary_lsb + 1) * BIT_W + 0.5
            parts.append(
                f'<line x1="{x:g}" y1="{row_y + BOX_TOP}" x2="{x:g}" '
                f'y2="{row_y + BOX_TOP + BOX_H}" stroke="#555555" stroke-width="0.8"/>'
            )

        for field, msb, lsb in fragments:
            left, right, cx = x_for_range(msb, lsb, row_high)
            fragment_width = right - left
            lines = split_label(field["label"], fragment_width)
            size = label_font_size(lines, fragment_width)
            if len(lines) == 1:
                parts.append(text(cx, row_y + 54, lines[0], size, "700"))
            else:
                start_y = row_y + (45 if len(lines) == 3 else 49)
                step = 13 if len(lines) == 3 else 16
                for line_index, line in enumerate(lines):
                    parts.append(text(cx, start_y + line_index * step, line, size, "700"))

        for field, msb, lsb in fragments:
            _, _, cx = x_for_range(msb, lsb, row_high)
            parts.append(text(cx, row_y + 96, field.get("type", ""), 14, "400"))

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main():
    if len(sys.argv) != 3:
        print("usage: make_bitfield_svg.py spec.json output-dir", file=sys.stderr)
        return 2
    spec_path = Path(sys.argv[1])
    out_dir = Path(sys.argv[2])
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    address = spec["address"].replace("_", "").replace(" ", "")
    register = slug(spec["register"])
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{address}_{register}_bitfield.svg"
    out_path.write_text(generate(spec), encoding="utf-8")
    print(out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
