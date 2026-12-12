#!/usr/bin/env python3
# Last Modified: Mon Apr  8 21:55:00 2024

import argparse
import sys
from os import path
from excel_parser import parse_excel, escape_latex
from verilog_latex_table_generator import write_reg_doc, write_reg_table, required_macros


def main():
    parser = argparse.ArgumentParser(
        prog='pulp_gen_table.py',
        description="Generate latex tables for the PULP documentation")
    parser.add_argument('filename', type=str, help='XLSX file to parse')
    parser.add_argument('-b,', '--base-address', type=str, default="0x00000000",
                        help="Base address in hexadecimal. Default is 0x00000000")
    parser.add_argument('-n,', '--name', type=str, default="UNNAMED",
                        help="IP name. Default is UNNAMED.")
    parser.add_argument('-o,', '--output', type=str,
                        help="Write to file instead of stdout")
    parser.add_argument('--dump-required-macros', action='store_true',
                        help="Print the required latex macros")
    parser.add_argument('--verbose', action='store_true',
                        help='Show more information about commands')
    args = parser.parse_args()

    if args.dump_required_macros:
        print(required_macros)
        return

    if not path.exists(args.filename):
        print(f"pulp_gen_table.py: File {args.filename} does not exist.", file=sys.stderr)
        sys.exit(-1)

    reglist, regmap, _ = parse_excel(args.filename, args.verbose)
    base_address = int(args.base_address, 16)

    if args.output:
        with open(args.output, "w") as f:
            old_stdout = sys.stdout
            sys.stdout = f
            try:
                write_reg_table(reglist, escape_latex(args.name), base_address)
                for regname, bitfields in regmap.items():
                    address = 0
                    reset = 0
                    for reg in reglist:
                        name, attrs = reg
                        if name == regname:
                            address = int(attrs['Address'], 16)
                            reset = int(attrs['Default Value'], 16)
                    write_reg_doc(regname, bitfields, address + base_address, reset, escape_latex(args.name))
            finally:
                sys.stdout = old_stdout
    else:
        write_reg_table(reglist, escape_latex(args.name), base_address)
        for regname, bitfields in regmap.items():
            address = 0
            reset = 0
            for reg in reglist:
                name, attrs = reg
                if name == regname:
                    address = int(attrs['Address'], 16)
                    reset = int(attrs['Default Value'], 16)
            write_reg_doc(regname, bitfields, address + base_address, reset, escape_latex(args.name))


if __name__ == "__main__":
    main()
