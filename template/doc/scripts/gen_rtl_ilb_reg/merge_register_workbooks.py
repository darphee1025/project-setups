#!/usr/bin/env python3
"""Merge low/high-address register workbooks while preserving Excel formulas."""

from __future__ import annotations

import argparse
import copy
import re
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.formula import Tokenizer
from openpyxl.formula.translate import Translator
from openpyxl.utils import get_column_letter


REGISTER_SHEETS = ("IPREGLIST_", "IPREGMAP_")
FORMULA_ERRORS = ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("inputs"))
    parser.add_argument("--output-dir", type=Path, default=Path("inputs"))
    return parser.parse_args()


def discover_inputs(input_dir: Path) -> tuple[Path, Path, Path]:
    candidates = sorted(
        path for path in input_dir.glob("*_registers_*.xlsx")
        if not path.name.startswith("~$") and path.stem.rsplit("_", 1)[-1] != "registers"
    )
    if len(candidates) != 2:
        names = ", ".join(path.name for path in candidates) or "none"
        raise RuntimeError(f"expected exactly two *_registers_*.xlsx inputs, found: {names}")

    prefixes = {re.sub(r"_registers_[^/]+$", "", path.stem) for path in candidates}
    if len(prefixes) != 1:
        raise RuntimeError("input filenames do not share the same <name>_registers_ prefix")
    output = Path(f"{prefixes.pop()}_registers.xlsx")

    address_ranges = [(minimum_register_address(path), path) for path in candidates]
    address_ranges.sort(key=lambda item: item[0])
    return address_ranges[0][1], address_ranges[1][1], output


def register_list_sheet(workbook):
    return next((ws for ws in workbook.worksheets if ws.title.startswith("IPREGLIST_")), None)


def minimum_register_address(path: Path) -> int:
    workbook = load_workbook(path, read_only=True, data_only=False)
    sheet = register_list_sheet(workbook)
    if sheet is None:
        raise RuntimeError(f"{path.name}: IPREGLIST sheet not found")
    addresses = []
    for row in range(2, sheet.max_row + 1):
        value = sheet.cell(row, 3).value
        if value is not None:
            addresses.append(int(str(value), 0))
    workbook.close()
    if not addresses:
        raise RuntimeError(f"{path.name}: no register addresses found")
    return min(addresses)


def last_populated_row(sheet) -> int:
    for row in range(sheet.max_row, 0, -1):
        if any(cell.value is not None for cell in sheet[row]):
            return row
    return 0


def last_populated_column(sheet, last_row: int) -> int:
    last_column = 0
    for row in sheet.iter_rows(min_row=1, max_row=last_row):
        for cell in row:
            if cell.value is not None:
                last_column = max(last_column, cell.column)
    return last_column


def matching_sheet(workbook, prefix: str):
    matches = [ws for ws in workbook.worksheets if ws.title.startswith(prefix)]
    if len(matches) != 1:
        raise RuntimeError(f"expected one sheet beginning with {prefix!r}")
    return matches[0]


def copy_cell(source, target, row_offset: int) -> None:
    value = source.value
    if source.data_type == "f":
        value = Translator(value, origin=source.coordinate).translate_formula(target.coordinate)
    target.value = value
    if source.has_style:
        target.font = copy.copy(source.font)
        target.fill = copy.copy(source.fill)
        target.border = copy.copy(source.border)
        target.alignment = copy.copy(source.alignment)
        target.number_format = source.number_format
        target.protection = copy.copy(source.protection)
    if source.comment is not None:
        target.comment = copy.copy(source.comment)
    if source.hyperlink is not None:
        target._hyperlink = copy.copy(source.hyperlink)


def append_sheet_rows(low_sheet, high_sheet) -> tuple[int, int, int]:
    low_last = last_populated_row(low_sheet)
    high_last = last_populated_row(high_sheet)
    if low_last < 1 or high_last < 2:
        raise RuntimeError(f"sheet {low_sheet.title}: source data is empty")
    if [low_sheet.cell(1, c).value for c in range(1, 16)] != [high_sheet.cell(1, c).value for c in range(1, 16)]:
        raise RuntimeError(f"sheet {low_sheet.title}: headers differ between workbooks")

    row_offset = low_last - 1
    max_column = max(last_populated_column(low_sheet, low_last), last_populated_column(high_sheet, high_last))
    for source_row in range(2, high_last + 1):
        target_row = source_row + row_offset
        source_dimension = high_sheet.row_dimensions[source_row]
        target_dimension = low_sheet.row_dimensions[target_row]
        target_dimension.height = source_dimension.height
        target_dimension.hidden = source_dimension.hidden
        target_dimension.outlineLevel = source_dimension.outlineLevel
        target_dimension.collapsed = source_dimension.collapsed
        for column in range(1, max_column + 1):
            copy_cell(high_sheet.cell(source_row, column), low_sheet.cell(target_row, column), row_offset)

    for merged_range in high_sheet.merged_cells.ranges:
        if merged_range.min_row >= 2:
            shifted = (
                f"{get_column_letter(merged_range.min_col)}{merged_range.min_row + row_offset}:"
                f"{get_column_letter(merged_range.max_col)}{merged_range.max_row + row_offset}"
            )
            low_sheet.merge_cells(shifted)
    return low_last, high_last - 1, row_offset


def validate(workbook, append_info: dict[str, tuple[int, int, int]]) -> tuple[int, int]:
    formula_count = 0
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if cell.data_type != "f":
                    continue
                formula_count += 1
                Tokenizer(cell.value)
                if any(error in cell.value for error in FORMULA_ERRORS):
                    raise RuntimeError(f"formula error token in {sheet.title}!{cell.coordinate}: {cell.value}")

    reglist = matching_sheet(workbook, "IPREGLIST_")
    register_names = []
    addresses = []
    for row in range(2, last_populated_row(reglist) + 1):
        name, address = reglist.cell(row, 1).value, reglist.cell(row, 3).value
        if name is None and address is None:
            continue
        register_names.append(str(name))
        addresses.append(int(str(address), 0))
    if len(register_names) != len(set(register_names)):
        raise RuntimeError("duplicate register names found after merge")
    if len(addresses) != len(set(addresses)):
        raise RuntimeError("duplicate register addresses found after merge")
    reglist_low_last, reglist_appended, _ = append_info[reglist.title]
    low_addresses = addresses[: reglist_low_last - 1]
    high_addresses = addresses[reglist_low_last - 1 : reglist_low_last - 1 + reglist_appended]
    if low_addresses != sorted(low_addresses):
        raise RuntimeError("low-address register source is not in ascending order")
    if high_addresses != sorted(high_addresses):
        raise RuntimeError("high-address register source is not in ascending order")

    regmap = matching_sheet(workbook, "IPREGMAP_")
    known = set(register_names)
    unknown = sorted({str(regmap.cell(row, 2).value) for row in range(2, last_populated_row(regmap) + 1)
                      if regmap.cell(row, 2).value is not None and str(regmap.cell(row, 2).value) not in known})
    if unknown:
        raise RuntimeError(f"IPREGMAP references unknown registers: {', '.join(unknown[:10])}")

    for sheet_name, (low_last, appended_rows, row_offset) in append_info.items():
        sheet = workbook[sheet_name]
        start = low_last + 1
        end = low_last + appended_rows
        for row in range(start, end + 1):
            for cell in sheet[row]:
                if cell.data_type == "f" and cell.row != row:
                    raise RuntimeError(f"unexpected formula row at {sheet.title}!{cell.coordinate}")
    return len(register_names), formula_count


def main() -> None:
    args = parse_args()
    low_path, high_path, output_name = discover_inputs(args.input_dir)
    low = load_workbook(low_path, data_only=False)
    high = load_workbook(high_path, data_only=False)

    append_info = {}
    for prefix in REGISTER_SHEETS:
        low_sheet = matching_sheet(low, prefix)
        high_sheet = matching_sheet(high, prefix)
        append_info[low_sheet.title] = append_sheet_rows(low_sheet, high_sheet)

    low.calculation.fullCalcOnLoad = True
    low.calculation.forceFullCalc = True
    low.calculation.calcMode = "auto"
    register_count, formula_count = validate(low, append_info)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    output_path = args.output_dir / output_name
    low.save(output_path)
    reopened = load_workbook(output_path, read_only=False, data_only=False)
    reopened_registers, reopened_formulas = validate(reopened, append_info)
    reopened.close()
    if (reopened_registers, reopened_formulas) != (register_count, formula_count):
        raise RuntimeError("saved workbook validation differs from in-memory workbook")

    print(f"low-address input : {low_path}")
    print(f"high-address input: {high_path}")
    print(f"output            : {output_path}")
    print(f"registers         : {register_count}")
    print(f"formulas preserved: {formula_count}")


if __name__ == "__main__":
    main()
