#!/usr/bin/env python3
"""Focused checks for the project-local 8/16-bit register SVG renderer."""

import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name("make_bitfield_svg.py")


def load_renderer():
    spec = importlib.util.spec_from_file_location("make_bitfield_svg", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BitfieldSvgTest(unittest.TestCase):
    def test_eight_bit_layout_stays_single_row(self):
        renderer = load_renderer()
        fields = [
            {"label": f"bit{bit}", "msb": bit, "lsb": bit, "type": "RW"}
            for bit in range(7, -1, -1)
        ]
        svg = renderer.generate({"address": "00H", "register": "reg8", "fields": fields})
        self.assertIn('height="112"', svg)
        self.assertNotIn('x="-', svg)
        self.assertEqual(svg.count('font-size="12" font-weight="400"'), 8)

    def test_sixteen_bit_layout_uses_two_complete_rows(self):
        renderer = load_renderer()
        fields = [
            {"label": f"out{bit}", "msb": bit, "lsb": bit, "type": "W"}
            for bit in range(15, -1, -1)
        ]
        svg = renderer.generate({"address": "04H", "register": "outreg", "fields": fields})
        self.assertIn('width="912" height="236"', svg)
        self.assertNotIn('x="-', svg)
        for bit in (15, 8, 7, 0):
            self.assertIn(f">{bit}</text>", svg)
        for label in ("out15", "out8", "out7", "out0"):
            self.assertIn(f">{label}</text>", svg)

    def test_overlap_is_rejected(self):
        renderer = load_renderer()
        fields = [
            {"label": "wide", "msb": 7, "lsb": 4, "type": "RW"},
            {"label": "overlap", "msb": 5, "lsb": 0, "type": "RW"},
        ]
        with self.assertRaisesRegex(ValueError, "overlap"):
            renderer.generate({"address": "00H", "register": "bad", "fields": fields})


if __name__ == "__main__":
    unittest.main()
