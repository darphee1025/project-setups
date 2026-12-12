#!/usr/bin/env python3





#  Last Modified: Mon Apr  8 21:55:00 2024


import argparse
import sys
import time
from os import path
from excel_parser import parse_excel
from verilog_latex_table_generator import write_reg_doc

parser = argparse.ArgumentParser(
    prog='pulp_gen_table.py',
    description="""Generate latex tables for the PULP documentation""")

parser.add_argument('filename', type=str, help='XLSX file to parse')

parser.add_argument('-b,', '--base-address', type=str, default="0x00000000",
                    help="""Assume that the registers of the IP are relative to the given base address.
                    Must be in hexadecimal notation. Default is 0x00000000""")
parser.add_argument('-n,', '--name', type=str, default="UNNAMED",
                    help="""Give the IP a name. Default is UNNAMED.""")
parser.add_argument('-o,', '--output', type=str,
                    help="""Write to file instead of
                    stdout""")
parser.add_argument('--dump-required-macros', action='store_true',
                    help="""Print the required latex macros to be able to use
                    the output of this tool""")
parser.add_argument('--verbose', action='store_true',
                    help='Show more information about commands')

args = parser.parse_args()


if __name__ == "__main__":

    if args.dump_required_macros:
        print(required_macros)
        exit(0)

    # redirect to stdout to file if desired
    sys.stdout = open(args.output, "w") if args.output else sys.stdout

    if not(path.exists(args.filename)):
        print("pulp_gen_latex_table.py: File " + args.filename + " does not exist.",
              file=sys.stderr)
        exit(-1)
    (reglist, regmap) = parse_excel(args.filename)
    #pprint.pprint("reglist"%reglist)
    #pprint.pprint("regmap"%regmap)
    base_address = int(args.base_address, 16)
    
    write_reg_table(reglist, escape_latex(args.name), base_address)

    for regname, bitfields in regmap.items():
        address = 0
        reset = 0
        # look up address and default value for register from reglist
        for reg in reglist:
            name, attrs = reg
            if name == regname:
                address = int(attrs['Address'], 16)
                reset = int(attrs['Default Value'], 16)

        # generate
        write_reg_doc(regname, bitfields, address + base_address,reset,escape_latex(args.name))

    if args.output:
        sys.stdout.close()
