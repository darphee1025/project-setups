#!/usr/bin/env python3
"""Generate a SystemVerilog register configuration package from register XLSX."""

from __future__ import annotations

import argparse
import keyword
import re
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

from gen_rom_dat import parse_int


DEFAULT_INPUT = "JWQ79803_registers_user.xlsx"
DEFAULT_SHEET = "IPREGMAP_rel1.0.0"
DEFAULT_OUTPUT = "jwq79803_user_reg_cfg_pkg.sv"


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
    "cross",
    "default",
    "do",
    "else",
    "end",
    "endcase",
    "endclass",
    "endfunction",
    "endpackage",
    "endtask",
    "enum",
    "event",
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
    "input",
    "int",
    "logic",
    "module",
    "new",
    "output",
    "package",
    "parameter",
    "reg",
    "return",
    "task",
    "typedef",
    "wire",
}


NORMAL_WRITE_TYPES = {"RW", "RMW"}
PULSE_WRITE_TYPES = {"RWC", "W1C", "RCW"}
READ_ONLY_TYPES = {"R", "RO", "RC"}


@dataclass(frozen=True)
class RegField:
    name: str
    raw_name: str
    reg_name: str
    addr: int
    low: int
    high: int
    width: int
    default: int
    host_access: str
    ip_access: str
    ports_output: bool


@dataclass(frozen=True)
class Register:
    name: str
    addr: int
    default: int
    has_normal_write: bool
    has_pulse_write: bool


def sv_ident(name: str, used: set[str]) -> str:
    text = re.sub(r"[^0-9A-Za-z_]+", "_", str(name).strip())
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text).lower()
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


def parse_reset_value(value: object, width: int) -> int:
    if value is None:
        return 0
    text = str(value).strip()
    if not text:
        return 0
    match = re.match(r"(?i)^\s*(\d+)'([bdh])([0-9a-f_xz]+)\s*$", text)
    if match:
        base = match.group(2).lower()
        digits = match.group(3).replace("_", "").replace("x", "0").replace("z", "0")
        radix = {"b": 2, "d": 10, "h": 16}[base]
        return int(digits, radix)
    parsed = parse_int(text)
    if parsed is None:
        return 0
    return parsed & ((1 << width) - 1)


def field_kind(host_access: str) -> str:
    access = host_access.upper().replace("/", "").replace("-", "")
    if access in NORMAL_WRITE_TYPES:
        return "normal"
    if access in PULSE_WRITE_TYPES:
        return "pulse"
    if access in READ_ONLY_TYPES:
        return "read_only"
    return "unsupported"


def parse_yes(value: object) -> bool:
    if value is None:
        return False
    text = str(value).strip().lower()
    return text in {"yes", "y", "true", "1"}


def read_fields(path: Path, sheet_name: str) -> tuple[list[Register], list[RegField]]:
    # Read formulas rather than cached values.  Merged workbooks are produced by
    # openpyxl and intentionally preserve formulas, but do not contain Excel's
    # cached results until opened by a spreadsheet application.
    wb = load_workbook(path, data_only=False)
    if sheet_name not in wb.sheetnames:
        raise SystemExit(f"sheet not found: {sheet_name}")
    ws = wb[sheet_name]

    reglist_name = next(
        (name for name in wb.sheetnames if name.startswith("IPREGLIST_")),
        None,
    )
    if reglist_name is None:
        raise SystemExit(f"IPREGLIST sheet not found in {path}")
    reglist = wb[reglist_name]
    register_info: dict[str, tuple[int, int]] = {}
    for row in range(2, reglist.max_row + 1):
        name = reglist.cell(row, 1).value
        address = reglist.cell(row, 3).value
        reset = reglist.cell(row, 8).value
        if name is None or address is None:
            continue
        register_info[str(name)] = (
            int(parse_int(address) or 0),
            int(parse_int(reset) or 0) & 0xFF,
        )

    used_names: set[str] = set()
    fields: list[RegField] = []
    reg_defaults: dict[int, int] = {}
    reg_names: dict[int, str] = {}
    reg_has_normal: dict[int, bool] = {}
    reg_has_pulse: dict[int, bool] = {}
    previous_reg: str | None = None
    previous_bit: int | None = None

    for row in range(2, ws.max_row + 1):
        raw_name = ws.cell(row, 1).value
        reg_name = ws.cell(row, 2).value
        bit_pos = ws.cell(row, 3).value
        size = ws.cell(row, 4).value
        host_access = ws.cell(row, 7).value
        ip_access = ws.cell(row, 8).value
        reset_bit = ws.cell(row, 13).value
        ports_output = ws.cell(row, 14).value
        if raw_name is None or reg_name is None or bit_pos is None:
            continue

        reg_key = str(reg_name)
        if reg_key not in register_info:
            raise ValueError(f"{path.name}: row {row} references unknown register {reg_key!r}")
        low = int(bit_pos)
        if isinstance(size, str) and size.startswith("="):
            width = 8 - low if previous_reg != reg_key else int(previous_bit) - low
        else:
            width = int(size)
        if width < 1 or low < 0 or low + width > 8:
            raise ValueError(
                f"{path.name}: invalid field range at {sheet_name}!A{row}: "
                f"low={low}, width={width}"
            )
        high = low + width - 1
        addr, reg_default = register_info[reg_key]
        access = str(host_access or "").strip().upper()
        if isinstance(reset_bit, str) and reset_bit.startswith("="):
            default = (reg_default >> low) & ((1 << width) - 1)
        else:
            default = parse_reset_value(reset_bit, width)
        reg_defaults[addr] = reg_default
        reg_names.setdefault(addr, sv_ident(str(reg_name), set()))

        kind = field_kind(access)
        if kind == "normal":
            reg_has_normal[addr] = True
        if kind == "pulse":
            reg_has_pulse[addr] = True

        fields.append(
            RegField(
                name=sv_ident(str(raw_name), used_names),
                raw_name=str(raw_name),
                reg_name=str(reg_name),
                addr=addr,
                low=low,
                high=high,
                width=width,
                default=default,
                host_access=access,
                ip_access=(
                    access
                    if isinstance(ip_access, str) and ip_access.startswith("=")
                    else str(ip_access or "").strip().upper()
                ),
                ports_output=parse_yes(ports_output),
            )
        )
        previous_reg = reg_key
        previous_bit = low

    registers = [
        Register(
            name=reg_names[addr],
            addr=addr,
            default=reg_defaults.get(addr, 0),
            has_normal_write=reg_has_normal.get(addr, False),
            has_pulse_write=reg_has_pulse.get(addr, False),
        )
        for addr in sorted(reg_names)
    ]
    fields.sort(key=lambda item: (item.addr, -item.high, item.low, item.name))
    return registers, fields


def sv_literal(width: int, value: int) -> str:
    hex_digits = max(1, (width + 3) // 4)
    return f"{width}'h{value:0{hex_digits}X}"


def generate_sv(
    package_name: str,
    class_name: str,
    registers: list[Register],
    fields: list[RegField],
) -> str:
    max_addr = max((reg.addr for reg in registers), default=0)
    depth = max(256, max_addr + 1)
    has_conf_sig = any(reg.addr == 0 for reg in registers)
    normal_fields = [field for field in fields if field_kind(field.host_access) == "normal"]
    example_normal_fields = [
        field for field in normal_fields if not (has_conf_sig and field.addr == 0)
    ]
    pulse_fields = [field for field in fields if field_kind(field.host_access) == "pulse"]
    read_only_fields = [
        field for field in fields if field_kind(field.host_access) == "read_only"
    ]
    ports_output_fields = [field for field in fields if field.ports_output]

    lines: list[str] = []
    lines.append("// Generated by gen_reg_cfg_sv.py. Do not edit by hand.")
    lines.append(f"package {package_name};")
    lines.append(f"  localparam int REG_MAP_DEPTH = {depth};")
    lines.append("  typedef bit [7:0] reg_addr_t;")
    lines.append("  typedef bit [7:0] reg_data_t;")
    lines.append("  typedef reg_data_t reg_data_map_t [0:REG_MAP_DEPTH-1];")
    lines.append("  typedef bit reg_valid_map_t [0:REG_MAP_DEPTH-1];")
    lines.append("")
    lines.append("  class config_crc8;")
    lines.append("    static function automatic bit [7:0] update_byte(bit [7:0] seed, bit [7:0] data);")
    lines.append("      bit [7:0] crc;")
    lines.append("      bit feedback;")
    lines.append("")
    lines.append("      crc = seed;")
    lines.append("      for (int bit_idx = 7; bit_idx >= 0; bit_idx--) begin")
    lines.append("        feedback = crc[7] ^ data[bit_idx];")
    lines.append("        crc = {crc[6:0], 1'b0};")
    lines.append("        if (feedback) begin")
    lines.append("          crc ^= 8'h4D;")
    lines.append("        end")
    lines.append("      end")
    lines.append("      return crc;")
    lines.append("    endfunction")
    lines.append("  endclass")
    lines.append("")
    lines.append(f"  class {class_name};")
    lines.append("    reg_data_map_t mirror;")
    lines.append("    reg_valid_map_t dirty;")
    lines.append("    reg_valid_map_t pulse_valid;")
    lines.append("    reg_data_map_t pulse_data;")
    lines.append("")
    lines.append("    function new();")
    lines.append("      reset();")
    lines.append("    endfunction")
    lines.append("")
    lines.append("    function void reset();")
    lines.append("      foreach (mirror[i]) begin")
    lines.append("        mirror[i] = 8'h00;")
    lines.append("        dirty[i] = 1'b0;")
    lines.append("        pulse_valid[i] = 1'b0;")
    lines.append("        pulse_data[i] = 8'h00;")
    lines.append("      end")
    for reg in registers:
        lines.append(f"      mirror[8'h{reg.addr:02X}] = 8'h{reg.default:02X}; // {reg.name}")
    lines.append("    endfunction")
    lines.append("")
    for field in normal_fields:
        if field.width == 1:
            lines.append(
                f"    function void set_{field.name}(bit value); "
                f"// {field.reg_name} 0x{field.addr:02X}[{field.high}] {field.host_access}"
            )
            lines.append(f"      mirror[8'h{field.addr:02X}][{field.low}] = value;")
        else:
            lines.append(
                f"    function void set_{field.name}(bit [{field.width - 1}:0] value); "
                f"// {field.reg_name} 0x{field.addr:02X}[{field.high}:{field.low}] {field.host_access}"
            )
            lines.append(
                f"      mirror[8'h{field.addr:02X}][{field.high}:{field.low}] = value;"
            )
        lines.append(f"      dirty[8'h{field.addr:02X}] = 1'b1;")
        lines.append("    endfunction")
        lines.append("")
    for field in pulse_fields:
        if field.width == 1:
            lines.append(
                f"    function void pulse_{field.name}(); "
                f"// {field.reg_name} 0x{field.addr:02X}[{field.high}] {field.host_access}"
            )
            lines.append(f"      pulse_data[8'h{field.addr:02X}][{field.low}] = 1'b1;")
        else:
            lines.append(
                f"    function void pulse_{field.name}(bit [{field.width - 1}:0] value = "
                f"{sv_literal(field.width, (1 << field.width) - 1)}); "
                f"// {field.reg_name} 0x{field.addr:02X}[{field.high}:{field.low}] {field.host_access}"
            )
            lines.append(
                f"      pulse_data[8'h{field.addr:02X}][{field.high}:{field.low}] = value;"
            )
        lines.append(f"      pulse_valid[8'h{field.addr:02X}] = 1'b1;")
        lines.append("    endfunction")
        lines.append("")
    for field in read_only_fields:
        if field.width == 1:
            lines.append(
                f"    function bit get_{field.name}(); "
                f"// read-only mirror {field.reg_name} 0x{field.addr:02X}[{field.high}]"
            )
            lines.append(f"      return mirror[8'h{field.addr:02X}][{field.low}];")
        else:
            lines.append(
                f"    function bit [{field.width - 1}:0] get_{field.name}(); "
                f"// read-only mirror {field.reg_name} 0x{field.addr:02X}[{field.high}:{field.low}]"
            )
            lines.append(
                f"      return mirror[8'h{field.addr:02X}][{field.high}:{field.low}];"
            )
        lines.append("    endfunction")
        lines.append("")
    if has_conf_sig:
        lines.append("    function bit [7:0] calc_config_crc(bit ext_en = 1'b0);")
        lines.append("      bit [7:0] crc;")
        lines.append("")
        lines.append("      crc = 8'h00;")
        for addr in range(1, 20):
            lines.append(
                f"      crc = config_crc8::update_byte(crc, mirror[8'h{addr:02X}]);"
            )
        lines.append("      if (ext_en) begin")
        lines.append("        crc = config_crc8::update_byte(crc, mirror[8'h70]);")
        lines.append("        crc = config_crc8::update_byte(crc, mirror[8'h71]);")
        lines.append("        crc = config_crc8::update_byte(crc, mirror[8'h72]);")
        lines.append("        crc = config_crc8::update_byte(crc, mirror[8'h7A]);")
        lines.append("      end")
        lines.append("      return crc;")
        lines.append("    endfunction")
        lines.append("")
        lines.append("    function void update_config_crc(bit ext_en = 1'b0);")
        lines.append("      set_crc(calc_config_crc(ext_en));")
        lines.append("    endfunction")
        lines.append("")
    lines.append("    function void clear_tracking();")
    lines.append("      foreach (dirty[i]) begin")
    lines.append("        dirty[i] = 1'b0;")
    lines.append("        pulse_valid[i] = 1'b0;")
    lines.append("        pulse_data[i] = 8'h00;")
    lines.append("      end")
    lines.append("    endfunction")
    lines.append("")
    lines.append("    task automatic build_mirror(output reg_data_map_t data);")
    lines.append("      foreach (data[i]) begin")
    lines.append("        data[i] = mirror[i];")
    lines.append("      end")
    lines.append("    endtask")
    lines.append("")
    lines.append("    task automatic build_all_writes(output reg_data_map_t data, output reg_valid_map_t valid);")
    lines.append("      foreach (data[i]) begin")
    lines.append("        data[i] = mirror[i];")
    lines.append("        valid[i] = 1'b0;")
    lines.append("      end")
    for reg in registers:
        if reg.has_normal_write:
            lines.append(f"      valid[8'h{reg.addr:02X}] = 1'b1; // {reg.name}")
    lines.append("    endtask")
    lines.append("")
    lines.append("    task automatic build_modified_writes(output reg_data_map_t data, output reg_valid_map_t valid);")
    lines.append("      foreach (data[i]) begin")
    lines.append("        data[i] = mirror[i] | pulse_data[i];")
    lines.append("        valid[i] = dirty[i] | pulse_valid[i];")
    lines.append("      end")
    lines.append("    endtask")
    lines.append("  endclass")
    lines.append("")
    lines.append("endpackage")
    lines.append("")
    lines.append("/*")
    lines.append("Type policy:")
    lines.append("  RW/RMW : generated set_<field>() and included in build_all_writes().")
    lines.append("  RWC/W1C: generated pulse_<field>(); only appears in build_modified_writes().")
    lines.append("  R/RO/RC: generated get_<field>() mirror helper; no normal write method.")
    lines.append("  Ports Output: fields marked Yes in Excel are parsed for RTL port generation.")
    if ports_output_fields:
        lines.append("")
        lines.append("Ports Output fields:")
        for field in ports_output_fields:
            if field.width == 1:
                bit_text = f"[{field.high}]"
            else:
                bit_text = f"[{field.high}:{field.low}]"
            lines.append(f"  {field.name}: {field.reg_name} 0x{field.addr:02X}{bit_text}")
    lines.append("")
    lines.append("Example:")
    lines.append(f"  import {package_name}::*;")
    lines.append(f"  {class_name} cfg;")
    lines.append("  reg_data_map_t wr_data;")
    lines.append("  reg_valid_map_t wr_valid;")
    lines.append("")
    lines.append("  initial begin")
    lines.append("    cfg = new();")
    if example_normal_fields:
        lines.append(
            f"    cfg.set_{example_normal_fields[0].name}("
            f"{sv_literal(example_normal_fields[0].width, example_normal_fields[0].default)});"
        )
    if has_conf_sig:
        lines.append("    cfg.update_config_crc();")
    if pulse_fields:
        lines.append(f"    cfg.pulse_{pulse_fields[0].name}();")
    lines.append("    cfg.build_modified_writes(wr_data, wr_valid);")
    lines.append("    foreach (wr_valid[addr]) begin")
    lines.append("      if (wr_valid[addr]) begin")
    lines.append("        // spi_write(addr[7:0], wr_data[addr]);")
    lines.append("      end")
    lines.append("    end")
    lines.append("  end")
    lines.append("*/")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate a SystemVerilog user register config package."
    )
    parser.add_argument("-i", "--input", default=DEFAULT_INPUT, help="input register xlsx")
    parser.add_argument("-s", "--sheet", default=DEFAULT_SHEET, help="register map sheet")
    parser.add_argument("-o", "--output", default=DEFAULT_OUTPUT, help="output .sv file")
    parser.add_argument(
        "--package",
        default="jwq79803_user_reg_cfg_pkg",
        help="generated SystemVerilog package name",
    )
    parser.add_argument(
        "--class-name",
        default="user_reg_cfg",
        help="generated SystemVerilog configuration class name",
    )
    args = parser.parse_args()

    registers, fields = read_fields(Path(args.input), args.sheet)
    output = generate_sv(args.package, args.class_name, registers, fields)
    Path(args.output).write_text(output, encoding="ascii")
    print(
        f"Generated {args.output}: {len(registers)} registers, {len(fields)} fields"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
