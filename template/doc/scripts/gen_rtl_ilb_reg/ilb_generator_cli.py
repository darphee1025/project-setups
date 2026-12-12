"""Common workbook validation and command-line handling for ILB generators."""

import argparse
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from excel_parser import parse_excel


def read_bank(filenames, base, verbose):
    registers = []
    fields = {}
    seen_addresses = set()
    signal_names = set()
    for filename in filenames:
        rows, groups, _ = parse_excel(str(filename), verbose)
        if set(groups) != {name for name, _ in rows}:
            raise ValueError(f"{filename}: register and field sheets list different registers")
        for name, attrs in rows:
            offset = int(attrs['Address'], 16)
            address = base + offset
            if not 0 <= address <= 255 or address in seen_addresses or name in fields:
                raise ValueError(f"{filename}: invalid or duplicate register {name} at {address:#x}")
            seen_addresses.add(address)
            attrs['Address'] = f'0x{address:02X}'
            mask = 0
            for field in groups[name]:
                lsb, width = field['Bit Position'], field['Size']
                if int(field['Address'], 16) != offset or not (0 <= lsb < lsb + width <= 8):
                    raise ValueError(f"{filename}: inconsistent address or bit range for {name}.{field['Bit field']}")
                bits = ((1 << width) - 1) << lsb
                if mask & bits:
                    raise ValueError(f"{filename}: overlapping fields in {name}")
                mask |= bits
                field['Address'] = attrs['Address']
                signal = field['Bit field'].lower()
                if signal in signal_names and signal != 'reserved':
                    signal = f"{signal}_{address:02x}_{lsb}"
                    if signal in signal_names:
                        raise ValueError(f"{filename}: ambiguous field name {signal}")
                    field['Bit field'] = signal
                signal_names.add(signal)
            fields[name] = groups[name]
            registers.append((name, attrs))
    if not registers:
        raise ValueError("empty register bank")
    return sorted(registers, key=lambda item: int(item[1]['Address'], 16)), fields


def generate(kind, emitter):
    parser = argparse.ArgumentParser(description=f"Generate ILB {kind} from register workbook(s)")
    parser.add_argument("filename", nargs="+", type=Path)
    parser.add_argument("-b", "--base-address", type=lambda value: int(value, 16), default=0,
                        help="hex offset added to workbook addresses (default 0)")
    parser.add_argument("-n", "--name", help="bank module name, shared by RTL, task and defines")
    parser.add_argument("-o", "--output", type=Path, help="destination (default stdout)")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    if not args.name:
        suffix = {"rtl": "", "task": "_task", "task_define": "_task_define"}[kind]
        args.name = (args.output.stem.removesuffix(suffix) if args.output
                     else "ilb_reg_bank_" + args.filename[0].stem.split("_registers_")[-1])
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", args.name):
        parser.error(f"invalid SystemVerilog module name: {args.name}")
    try:
        registers, fields = read_bank(args.filename, args.base_address, args.verbose)
        rendered = StringIO()
        with redirect_stdout(rendered):
            if kind == "task_define":
                emitter(args, fields)
            else:
                emitter(args, registers, fields)
        if args.output:
            with TemporaryDirectory(dir=args.output.parent) as staging:
                artifact = Path(staging) / args.output.name
                artifact.write_text(rendered.getvalue(), encoding="utf-8")
                artifact.chmod(0o755)
                artifact.replace(args.output)
        else:
            sys.stdout.write(rendered.getvalue())
    except (OSError, ValueError) as err:
        parser.exit(1, f"{parser.prog}: {err}\n")
