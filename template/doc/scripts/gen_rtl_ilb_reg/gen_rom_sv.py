#!/usr/bin/env python3
"""Generate a SystemVerilog efuse ROM config package from the OTP workbook."""

from __future__ import annotations

import argparse
import keyword
import re
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

from gen_rom_dat import byte_from_row, modbus_crc16, parse_int


DEFAULT_INPUT = "JWQ79803_OTP_Config.xlsm"
DEFAULT_SHEET = "efuse_table"
DEFAULT_OUTPUT = "jwq79803_efuse_rom_pkg.sv"


SV_KEYWORDS = {
    "alias",
    "always",
    "and",
    "assert",
    "assign",
    "automatic",
    "begin",
    "bit",
    "break",
    "byte",
    "case",
    "class",
    "clocking",
    "config",
    "const",
    "constraint",
    "continue",
    "cover",
    "covergroup",
    "coverpoint",
    "cross",
    "default",
    "do",
    "else",
    "end",
    "endcase",
    "endclass",
    "endclocking",
    "endconfig",
    "endfunction",
    "endgenerate",
    "endmodule",
    "endpackage",
    "endtask",
    "enum",
    "event",
    "extern",
    "for",
    "foreach",
    "forever",
    "fork",
    "function",
    "generate",
    "genvar",
    "if",
    "import",
    "initial",
    "inout",
    "input",
    "int",
    "integer",
    "interface",
    "join",
    "localparam",
    "logic",
    "module",
    "new",
    "or",
    "output",
    "package",
    "parameter",
    "ref",
    "reg",
    "return",
    "signed",
    "static",
    "string",
    "struct",
    "task",
    "typedef",
    "union",
    "unsigned",
    "var",
    "virtual",
    "void",
    "while",
    "wire",
}


@dataclass(frozen=True)
class Field:
    name: str
    raw_name: str
    addr: int
    row: int
    bit_high: int
    bit_low: int
    width: int
    default: int


@dataclass(frozen=True)
class ByteInfo:
    addr: int
    row: int
    default: int


def sv_ident(name: str, used: set[str]) -> str:
    text = re.sub(r"[^0-9A-Za-z_]+", "_", name.strip())
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text)
    text = text.lower()
    text = re.sub(r"_+", "_", text).strip("_")
    if not text:
        text = "field"
    if text[0].isdigit():
        text = f"f_{text}"
    if text in SV_KEYWORDS or keyword.iskeyword(text):
        text = f"{text}_field"

    base = text
    idx = 1
    while text in used:
        idx += 1
        text = f"{base}_{idx}"
    used.add(text)
    return text


def bit_from_col(col: int) -> int:
    return 14 - col


def field_default(ws, row: int, first_col: int, last_col: int) -> int:
    value = 0
    for col in range(first_col, last_col + 1):
        bit_value = ws.cell(row + 1, col).value
        if bit_value is None:
            bit = 0
        elif str(bit_value).strip() in ("0", "1"):
            bit = int(str(bit_value).strip())
        else:
            parsed = parse_int(bit_value)
            if parsed is None:
                bit = 0
            else:
                return parsed
        value = (value << 1) | bit
    return value


def merged_col_span(ws, row: int, col: int) -> tuple[int, int]:
    for merged in ws.merged_cells.ranges:
        if (
            merged.min_row <= row <= merged.max_row
            and merged.min_col <= col <= merged.max_col
        ):
            return max(7, merged.min_col), min(14, merged.max_col)
    return col, col


def read_model(path: Path, sheet_name: str) -> tuple[list[ByteInfo], list[Field]]:
    wb = load_workbook(path, data_only=True, keep_vba=True)
    if sheet_name not in wb.sheetnames:
        raise SystemExit(f"sheet not found: {sheet_name}")
    ws = wb[sheet_name]

    bytes_: list[ByteInfo] = []
    fields: list[Field] = []
    used_names: set[str] = set()

    for row in range(3, ws.max_row + 1, 2):
        addr = parse_int(ws.cell(row, 3).value)
        if addr is None:
            continue
        byte_value, _source = byte_from_row(ws, row)
        bytes_.append(ByteInfo(addr=addr, row=row, default=byte_value))

        processed_cols: set[int] = set()
        for col in range(7, 15):
            if col in processed_cols:
                continue
            raw_name = ws.cell(row, col).value
            if raw_name is None or str(raw_name).strip() == "":
                processed_cols.add(col)
                continue

            first_col, last_col = merged_col_span(ws, row, col)
            for used_col in range(first_col, last_col + 1):
                processed_cols.add(used_col)

            raw = str(raw_name).strip()
            if raw.lower().startswith("crc16"):
                continue

            high = bit_from_col(first_col)
            low = bit_from_col(last_col)
            width = high - low + 1
            default = field_default(ws, row, first_col, last_col)
            name = sv_ident(raw, used_names)
            fields.append(
                Field(
                    name=name,
                    raw_name=raw,
                    addr=addr,
                    row=row,
                    bit_high=high,
                    bit_low=low,
                    width=width,
                    default=default,
                )
            )

    if not bytes_:
        raise SystemExit(f"no efuse bytes found in {sheet_name}")
    bytes_.sort(key=lambda item: item.addr)
    fields.sort(key=lambda item: (item.addr, -item.bit_high, item.name))
    return bytes_, fields


def sv_literal(width: int, value: int) -> str:
    hex_digits = max(1, (width + 3) // 4)
    return f"{width}'h{value:0{hex_digits}X}"


def generate_sv(package_name: str, bytes_: list[ByteInfo], fields: list[Field]) -> str:
    depth = max(item.addr for item in bytes_) + 1
    defaults = [0] * depth
    for item in bytes_:
        defaults[item.addr] = item.default

    # Keep generated CRC defaults consistent with the workbook data model.
    crc = modbus_crc16(defaults[: depth - 2])
    defaults[depth - 2] = crc & 0xFF
    defaults[depth - 1] = (crc >> 8) & 0xFF

    lines: list[str] = []
    lines.append("// Generated by gen_rom_sv.py. Do not edit by hand.")
    lines.append(f"package {package_name};")
    lines.append(f"  localparam int EFUSE_ROM_DEPTH = {depth};")
    lines.append("  localparam int EFUSE_ROM_BITS = EFUSE_ROM_DEPTH * 8;")
    lines.append("  typedef bit [7:0] efuse_rom_t [0:EFUSE_ROM_DEPTH-1];")
    lines.append("  typedef bit [EFUSE_ROM_BITS-1:0] efuse_bits_t;")
    lines.append("")
    lines.append("  class efuse_rom_cfg;")
    lines.append("    // Pattern code may override any field before calling build_rom().")
    for field in fields:
        if field.width == 1:
            lines.append(
                f"    bit {field.name} = {sv_literal(1, field.default)}; "
                f"// byte 0x{field.addr:02X}[{field.bit_high}] {field.raw_name}"
            )
        else:
            lines.append(
                f"    bit [{field.width - 1}:0] {field.name} = "
                f"{sv_literal(field.width, field.default)}; "
                f"// byte 0x{field.addr:02X}[{field.bit_high}:{field.bit_low}] "
                f"{field.raw_name}"
            )
    lines.append("")
    lines.append("    task automatic build_rom(output efuse_rom_t rom);")
    lines.append("      bit [15:0] crc;")
    lines.append("      int unsigned i;")
    lines.append("")
    lines.append("      foreach (rom[i]) begin")
    lines.append("        rom[i] = 8'h00;")
    lines.append("      end")
    for addr, value in enumerate(defaults):
        lines.append(f"      rom[{addr}] = 8'h{value:02X};")
    lines.append("")
    for field in fields:
        if field.width == 1:
            lines.append(
                f"      rom[{field.addr}][{field.bit_low}] = {field.name};"
            )
        else:
            lines.append(
                f"      rom[{field.addr}][{field.bit_high}:{field.bit_low}] = "
                f"{field.name};"
            )
    lines.append("")
    lines.append("      crc = 16'hFFFF;")
    lines.append("      for (i = 0; i < EFUSE_ROM_DEPTH - 2; i++) begin")
    lines.append("        crc = crc ^ {8'h00, rom[i]};")
    lines.append("        repeat (8) begin")
    lines.append("          if (crc[0]) begin")
    lines.append("            crc = (crc >> 1) ^ 16'hA001;")
    lines.append("          end else begin")
    lines.append("            crc = crc >> 1;")
    lines.append("          end")
    lines.append("        end")
    lines.append("      end")
    lines.append(f"      rom[EFUSE_ROM_DEPTH - 2] = crc[7:0];")
    lines.append(f"      rom[EFUSE_ROM_DEPTH - 1] = crc[15:8];")
    lines.append("    endtask")
    lines.append("")
    lines.append("    task automatic build_bits(output efuse_bits_t bits);")
    lines.append("      efuse_rom_t rom;")
    lines.append("      int unsigned i;")
    lines.append("")
    lines.append("      build_rom(rom);")
    lines.append("      bits = '0;")
    lines.append("      for (i = 0; i < EFUSE_ROM_DEPTH; i++) begin")
    lines.append("        bits[i*8 +: 8] = rom[i];")
    lines.append("      end")
    lines.append("    endtask")
    lines.append("  endclass")
    lines.append("")
    lines.append("endpackage")
    lines.append("")
    lines.append("/*")
    lines.append("Example:")
    lines.append(f"  import {package_name}::*;")
    lines.append("  efuse_rom_t efuse_mem;")
    lines.append("  efuse_bits_t efuse_bits;")
    lines.append("  efuse_rom_cfg efuse_cfg;")
    lines.append("")
    lines.append("  initial begin")
    lines.append("    efuse_cfg = new();")
    if fields:
        lines.append(f"    // efuse_cfg.{fields[0].name} = {sv_literal(fields[0].width, fields[0].default)};")
    lines.append("    efuse_cfg.build_rom(efuse_mem);")
    lines.append("    efuse_cfg.build_bits(efuse_bits);")
    lines.append("  end")
    lines.append("*/")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate a SystemVerilog efuse ROM config package."
    )
    parser.add_argument("-i", "--input", default=DEFAULT_INPUT, help="input .xlsm file")
    parser.add_argument("-s", "--sheet", default=DEFAULT_SHEET, help="sheet name")
    parser.add_argument("-o", "--output", default=DEFAULT_OUTPUT, help="output .sv file")
    parser.add_argument(
        "--package",
        default="jwq79803_efuse_rom_pkg",
        help="generated SystemVerilog package name",
    )
    args = parser.parse_args()

    bytes_, fields = read_model(Path(args.input), args.sheet)
    output = generate_sv(args.package, bytes_, fields)
    Path(args.output).write_text(output, encoding="ascii")
    print(
        f"Generated {args.output}: {len(bytes_)} bytes, {len(fields)} named fields"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
