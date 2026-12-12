#!/usr/bin/env python3
"""Generate ILB register task from Excel."""

from ilb_generator_cli import generate
from verilog_task_generator import gen_task_block


if __name__ == "__main__":
    generate("task", gen_task_block)
