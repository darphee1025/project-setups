#!/usr/bin/env python3
"""Generate ILB register task define from Excel."""

from ilb_generator_cli import generate
from verilog_task_define_generator import gen_task_define_block


if __name__ == "__main__":
    generate("task_define", gen_task_define_block)
