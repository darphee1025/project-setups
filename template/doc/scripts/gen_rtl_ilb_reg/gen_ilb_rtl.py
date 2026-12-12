#!/usr/bin/env python3
"""Generate ILB register rtl from Excel."""

from ilb_generator_cli import generate
from verilog_rtl_generator import gen_rtl_block


if __name__ == "__main__":
    generate("rtl", gen_rtl_block)
