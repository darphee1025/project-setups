#!/usr/bin/env python3
"""Generate a ROM .dat file from JWQ79803_OTP_Config.xlsm."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from openpyxl import load_workbook


DEFAULT_INPUT = "JWQ79803_OTP_Config.xlsm"
DEFAULT_SHEET = "efuse_table"
DEFAULT_OUTPUT = "rom.dat"


@dataclass(frozen=True)
class ByteEntry:
    addr: int
    value: int
    row: int
    source: str


def parse_int(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)

    text = str(value).strip()
    if not text:
        return None
    if text.lower().startswith("0x"):
        return int(text[2:], 16)
    if all(ch in "0123456789abcdefABCDEF" for ch in text):
        return int(text, 16)
    return int(text, 10)


def parse_bit(value: object) -> int:
    if value is None:
        return 0
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        if value in (0, 1):
            return value
        raise ValueError(f"bit value must be 0/1, got {value!r}")
    if isinstance(value, float) and value in (0.0, 1.0):
        return int(value)

    text = str(value).strip()
    if text in ("", "-"):
        return 0
    if text in ("0", "1"):
        return int(text)
    raise ValueError(f"bit value must be 0/1, got {value!r}")


def byte_from_bit_cells(values: Iterable[object]) -> int:
    value = 0
    for bit_value in values:
        value = (value << 1) | parse_bit(bit_value)
    return value


def byte_from_row(ws, row: int) -> tuple[int, str]:
    bit_values = [ws.cell(row + 1, col).value for col in range(7, 15)]

    # Normal rows use G:N as bit7..bit0. CRC rows in the current workbook store
    # the whole byte as a hex string in G of the following row.
    try:
        return byte_from_bit_cells(bit_values), "bits G:N"
    except ValueError:
        pass

    first = bit_values[0]
    rest = bit_values[1:]
    if first is not None and all(v is None for v in rest):
        value = parse_int(first)
        if value is None or not 0 <= value <= 0xFF:
            raise ValueError(f"row {row + 1} has invalid byte value {first!r}")
        return value, "hex G"

    raise ValueError(f"row {row + 1} is neither bit7..bit0 nor a hex byte")


def read_entries(path: Path, sheet_name: str) -> list[ByteEntry]:
    wb = load_workbook(path, data_only=True, keep_vba=True)
    if sheet_name not in wb.sheetnames:
        raise SystemExit(f"sheet not found: {sheet_name}")

    ws = wb[sheet_name]
    entries: list[ByteEntry] = []
    for row in range(3, ws.max_row + 1, 2):
        addr = parse_int(ws.cell(row, 3).value)
        if addr is None:
            continue
        value, source = byte_from_row(ws, row)
        if not 0 <= value <= 0xFF:
            raise ValueError(f"row {row} byte value out of range: {value}")
        entries.append(ByteEntry(addr=addr, value=value, row=row, source=source))

    if not entries:
        raise SystemExit(f"no byte entries found in sheet {sheet_name}")
    return entries


def modbus_crc16(data: Iterable[int]) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
            crc &= 0xFFFF
    return crc


def build_rom(entries: list[ByteEntry], depth: int | None) -> tuple[list[int], list[str]]:
    inferred_depth = max(entry.addr for entry in entries) + 1
    if depth is None:
        depth = inferred_depth
    if depth < 2:
        raise SystemExit("depth must be at least 2 because the last two bytes are CRC16")

    rom = [0] * depth
    comments = ["no define"] * depth
    for entry in entries:
        if entry.addr >= depth:
            continue
        if comments[entry.addr] != "no define":
            raise SystemExit(f"duplicate physical byte address 0x{entry.addr:X}")
        rom[entry.addr] = entry.value
        comments[entry.addr] = f"byte{entry.addr} row{entry.row} {entry.source}"

    crc = modbus_crc16(rom[: depth - 2])
    crc_low = crc & 0xFF
    crc_high = (crc >> 8) & 0xFF
    old_low = rom[depth - 2]
    old_high = rom[depth - 1]

    if (old_low, old_high) != (crc_low, crc_high):
        print(
            "CRC16 mismatch: "
            f"byte{depth - 1}=0x{old_high:02X}, byte{depth - 2}=0x{old_low:02X}; "
            f"expected byte{depth - 1}=0x{crc_high:02X}, byte{depth - 2}=0x{crc_low:02X}. "
            "Generated ROM data is corrected.",
            file=sys.stderr,
        )
        rom[depth - 2] = crc_low
        rom[depth - 1] = crc_high
        comments[depth - 2] = f"byte{depth - 2} modbus_crc16_low corrected"
        comments[depth - 1] = f"byte{depth - 1} modbus_crc16_high corrected"
    else:
        comments[depth - 2] = f"byte{depth - 2} modbus_crc16_low ok"
        comments[depth - 1] = f"byte{depth - 1} modbus_crc16_high ok"

    return rom, comments


def write_rom(path: Path, rom: list[int], comments: list[str], fmt: str) -> None:
    lines: list[str] = []
    for addr in range(len(rom) - 1, -1, -1):
        if fmt == "plain":
            lines.append(f"{rom[addr]:02X}")
        elif fmt == "addr":
            width = max(2, len(f"{len(rom) - 1:X}"))
            lines.append(f"@{addr:0{width}X} {rom[addr]:02X} // {comments[addr]}")
        else:
            raise AssertionError(fmt)
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate descending ROM bytes from efuse_table."
    )
    parser.add_argument("-i", "--input", default=DEFAULT_INPUT, help="input .xlsm file")
    parser.add_argument("-s", "--sheet", default=DEFAULT_SHEET, help="sheet name")
    parser.add_argument("-d", "--depth", type=int, default=None, help="ROM depth in bytes")
    parser.add_argument("-o", "--output", default=DEFAULT_OUTPUT, help="output .dat file")
    parser.add_argument(
        "--format",
        choices=("plain", "addr"),
        default="plain",
        help="plain: one hex byte per line; addr: @ADDR DATA // comment",
    )
    args = parser.parse_args()

    entries = read_entries(Path(args.input), args.sheet)
    rom, comments = build_rom(entries, args.depth)
    write_rom(Path(args.output), rom, comments, args.format)

    crc = (rom[-1] << 8) | rom[-2]
    print(
        f"Generated {args.output}: depth={len(rom)}, "
        f"order=byte{len(rom) - 1}..byte0, modbus_crc16=0x{crc:04X}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
