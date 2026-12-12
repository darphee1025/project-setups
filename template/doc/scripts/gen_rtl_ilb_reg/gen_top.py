#!/usr/bin/env python3
"""
Generate top-level SystemVerilog module port list from Excel interface sheet.
"""

from __future__ import annotations

import argparse
import re
import sys
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter


DEFAULT_SHEET = "interface"
DEFAULT_MODULE = "dig_top"

# Column heuristic patterns
COL_PATTERNS = {
    "pin_name": ["ip pin name", "pin name"],
    "direction": ["direction"],
    "size": ["size"],
    "description": ["description"],
}

SKIP_NAMES = {"Group", "IP Pin Name", "dig_top Interface description"}

SCAN_HEADERS = ("DC Scan Value", "AC Scan Value", "IDDQ Scan Value")
INTERFACE_HEADERS = ("Dig_top name", "Dig_core name", "Size", "Direction", "Description", *SCAN_HEADERS)
TOP_NAME = re.compile(r"(A2D_[A-Za-z0-9_]+|D2A_[A-Za-z0-9_]+)(?:<(\d+):(\d+)>)?")
CORE_NAME = re.compile(r"[a-z_][a-z0-9_]*")
SV_KEYWORDS = frozenset("""
accept_on alias always always_comb always_ff always_latch and assert assign assume automatic
before begin bind bins binsof bit break buf bufif0 bufif1 byte case casex casez cell chandle
checker class clocking cmos config const constraint context continue cover covergroup coverpoint
cross deassign default defparam design disable dist do edge else end endcase endchecker endclass
endclocking endconfig endfunction endgenerate endgroup endinterface endmodule endpackage endprimitive
endprogram endproperty endspecify endsequence endtable endtask enum event eventually expect export
extends extern final first_match for force foreach forever fork forkjoin function generate genvar
global highz0 highz1 if iff ifnone ignore_bins illegal_bins implements implies import incdir include
initial inout input inside instance int integer interconnect interface intersect join join_any
join_none large let liblist library local localparam logic longint macromodule matches medium modport
module nand negedge nettype new nexttime nmos nor noshowcancelled not notif0 notif1 null or output
package packed parameter pmos posedge primitive priority program property protected pull0 pull1
pulldown pullup pulsestyle_ondetect pulsestyle_onevent pure rand randc randcase randsequence
rcmos real realtime ref reg reject_on release repeat restrict return rnmos rpmos rtran rtranif0
rtranif1 s_always s_eventually s_nexttime s_until s_until_with scalared sequence shortint shortreal
showcancelled signed small soft solve specify specparam static string strong strong0 strong1 struct
super supply0 supply1 sync_accept_on sync_reject_on table tagged task this throughout time timeprecision
timeunit tran tranif0 tranif1 tri tri0 tri1 triand trior trireg type typedef union unique unique0
unsigned until until_with untyped use uwire var vectored virtual void wait wait_order wand weak weak0
weak1 while wildcard wire with within wor xnor xor
""".split())


@dataclass(frozen=True)
class InterfacePort:
    row: int
    top: str
    core: str
    direction: str
    width: int
    packed: str
    description: str
    scan_values: tuple[str | None, str | None, str | None]


def read_interface_ports(path, sheet=DEFAULT_SHEET) -> list[InterfacePort]:
    """Read paired top/core ports in spreadsheet order, retaining original bit indices."""
    with closing(load_workbook(path, read_only=True, data_only=False)) as workbook:
        if sheet not in workbook.sheetnames:
            raise ValueError(f"worksheet {sheet!r} not found")
        rows = workbook[sheet].iter_rows(min_row=2, values_only=True)
        headers = [str(value or "").strip().lower() for value in next(rows, ())]
        columns = {}
        for name in INTERFACE_HEADERS:
            if headers.count(name.lower()) != 1:
                raise ValueError(f"{sheet} row 2: expected exactly one {name!r} column")
            columns[name] = headers.index(name.lower())

        ports = []
        seen_top, seen_core = {}, {}
        for row_index, values in enumerate(rows, 3):
            if not any(value is not None and value != "" for value in values):
                continue
            where = f"{sheet} row {row_index}"
            fields = {name: str(values[i]).strip() if i < len(values) and values[i] is not None else ""
                      for name, i in columns.items()}
            top = TOP_NAME.fullmatch(fields["Dig_top name"])
            if not top:
                raise ValueError(f"{where}: invalid Dig_top name {fields['Dig_top name']!r}")
            top_name, left, right = top.groups()
            core_name = fields["Dig_core name"]
            if not CORE_NAME.fullmatch(core_name) or core_name in SV_KEYWORDS:
                raise ValueError(f"{where}: invalid Dig_core name {core_name!r}")
            for name, seen in ((top_name, seen_top), (core_name, seen_core)):
                if name in seen:
                    raise ValueError(f"{where}: duplicate {name!r} (first in row {seen[name]})")
                seen[name] = row_index

            width = 1 if left is None else abs(int(left) - int(right)) + 1
            if not fields["Size"].isdecimal() or int(fields["Size"]) != width:
                raise ValueError(f"{where}: Size {fields['Size']!r} disagrees with {top.group()!r} ({width} bits)")
            packed = "" if left is None else f"[{int(left)}:{int(right)}]"
            expected = "input" if top_name.startswith("A2D_") else "output"
            direction = fields["Direction"].lower()
            # The demo formula often has no cached value after a spreadsheet-tool save.
            # Evaluate only its known LEFT/IFS mapping and verify its cell reference.
            if direction.startswith("="):
                cell = get_column_letter(columns["Dig_top name"] + 1).lower() + str(row_index)
                formula = direction.replace(" ", "").replace("$", "")
                pattern = (rf'=(?:_xlfn\.)?ifs\(left\({cell},4\)="a2d_","input",'
                           rf'left\({cell},4\)="d2a_","output",true,"[^"]*"\)')
                if not re.fullmatch(pattern, formula):
                    raise ValueError(f"{where}: unsupported Direction formula {fields['Direction']!r}")
                direction = expected
            if direction != expected:
                raise ValueError(f"{where}: Direction {direction!r} disagrees with {top_name!r} ({expected})")

            description = " ".join(fields["Description"].split())
            scans = tuple(fields[name] or None for name in SCAN_HEADERS)
            ports.append(InterfacePort(row_index, top_name, core_name, direction, width,
                                       packed, description, scans))
        if not ports:
            raise ValueError(f"{sheet}: empty interface")
        return ports


def find_column(df, key):
    """Find the best matching column name for a given key."""
    candidates = COL_PATTERNS.get(key, [key])
    for col in df.columns:
        col_lower = str(col).lower().strip()
        for cand in candidates:
            if cand in col_lower:
                return col
    return None


def parse_size(value):
    """Parse size cell: NaN/empty -> 1, else int."""
    if pd.isna(value):
        return 1
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return 1


def prepare_port(direction: str, size: int, name: str, desc: str = "") -> dict:
    """Return the structured pieces of one SV port declaration.

    The final aligned line is produced later by :func:`render_port`, once the
    longest port name is known, so the trailing ",//" comment column lines up
    across every port.
    """
    dir_lower = direction.lower().strip()

    if "inout" in dir_lower:
        dir_str = "inout  logic"
    elif "output" in dir_lower or "out" in dir_lower:
        dir_str = "output logic"
    else:
        dir_str = "input  logic"

    width_str = f"[{size-1}:0]" if size > 1 else ""

    desc = desc.strip() if desc else ""
    if desc and desc.lower() != "nan":
        # Collapse multi-line descriptions into a single-line comment.
        desc = desc.replace("\n", " ").replace("\r", "")
        # Truncate very long descriptions.
        if len(desc) > 120:
            desc = desc[:117] + "..."
    else:
        desc = ""

    return {"dir": dir_str, "width": width_str, "name": name, "desc": desc}


def render_port(port: dict, name_width: int, is_last: bool) -> str:
    """Render one aligned SV port line.

    ``name`` is padded to ``name_width`` so the trailing ",//" (and the comment
    after it) lines up across every port. The last port drops the separator
    comma; when it carries a comment, a space takes the comma's column so the
    comment stays aligned with the others.
    """
    prefix = f"    {port['dir']} {port['width']:14s} "
    name = port["name"]

    if port["desc"]:
        sep = " " if is_last else ","
        return f"{prefix}{name:{name_width}s}{sep}// {port['desc']}"

    sep = "" if is_last else ","
    return f"{prefix}{name}{sep}"


def generate_top(input_file: str, sheet_name: str, output_file: str, module_name: str):
    df = pd.read_excel(input_file, sheet_name=sheet_name, header=1)
    # Locate columns
    pin_name_col = find_column(df, "pin_name")
    direction_col = find_column(df, "direction")
    size_col = find_column(df, "size")
    description_col = find_column(df, "description")

    if not pin_name_col:
        if {"dig_top name", "dig_core name"} <= {str(col).strip().lower() for col in df.columns}:
            raise ValueError("Paired MPW ports use gen_scan_wrap.py. See gen_scan_wrap.py --help.")
        raise ValueError("Could not find 'IP Pin Name' column")
    if not direction_col:
        raise ValueError("Could not find 'Direction' column")

    inputs = []
    outputs = []
    inouts = []
    output_names = []
    skipped = 0
    no_direction = 0

    # Skip header row if it's part of the data
    for _, row in df.iterrows():
        pin_name = str(row[pin_name_col]).strip() if pd.notna(row[pin_name_col]) else ""

        if not pin_name or pin_name in SKIP_NAMES:
            skipped += 1
            continue

        direction = str(row[direction_col]).strip() if pd.notna(row[direction_col]) else ""
        if not direction:
            no_direction += 1
            continue

        size = parse_size(row[size_col]) if size_col else 1
        desc = str(row[description_col]).strip() if description_col and pd.notna(row[description_col]) else ""

        port = prepare_port(direction, size, pin_name, desc)

        dir_lower = direction.lower()
        if "inout" in dir_lower:
            inouts.append(port)
        elif "output" in dir_lower or "out" in dir_lower:
            outputs.append(port)
            output_names.append(pin_name)
        else:
            inputs.append(port)

    # Render every port with the name padded to a common width so the trailing
    # ",//" comment column lines up. The last port drops the separator comma.
    ordered = inputs + outputs + inouts
    name_width = max((len(p["name"]) for p in ordered), default=0)
    last_idx = len(ordered) - 1
    all_ports = [
        render_port(p, name_width, is_last=(idx == last_idx))
        for idx, p in enumerate(ordered)
    ]

    # Write output
    lines = [
        f"`timescale 1ns/10ps",
        f"module {module_name} (",
    ]
    lines.extend(all_ports)
    lines.append(");")
    lines.append("")

    # Default-drive every output to 0 so the generated stub elaborates cleanly.
    # Pad the name so the "=" lines up across all assignments.
    if output_names:
        assign_width = max(len(name) for name in output_names)
        for name in output_names:
            lines.append(f"    assign {name:{assign_width}s} = '0;")
        lines.append("")

    lines.append(f"endmodule // {module_name}")
    lines.append("")

    with open(output_file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"Generated: {output_file}")
    print(f"  Total ports: {len(all_ports)}")
    print(f"    Inputs : {len(inputs)}")
    print(f"    Outputs: {len(outputs)}")
    print(f"    Inouts : {len(inouts)}")
    if skipped:
        print(f"  Skipped rows: {skipped}")
    if no_direction:
        print(f"  Rows without direction: {no_direction}")


def main():
    parser = argparse.ArgumentParser(
        description="Generate top-level SystemVerilog port list from Excel"
    )
    parser.add_argument("-i", "--input", required=True,
                        help="Input Excel file")
    parser.add_argument("-s", "--sheet", default=DEFAULT_SHEET,
                        help=f"Sheet name (default: {DEFAULT_SHEET})")
    parser.add_argument("-o", "--output", required=True,
                        help="Output SystemVerilog file")
    parser.add_argument("-m", "--module", default=DEFAULT_MODULE,
                        help=f"Module name (default: {DEFAULT_MODULE})")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Print verbose information")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: Input file not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    try:
        generate_top(args.input, args.sheet, args.output, args.module)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
