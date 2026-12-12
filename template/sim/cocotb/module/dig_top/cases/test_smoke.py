"""Minimal placeholder check; replace with project requirements."""
import json
import os
from pathlib import Path
import cocotb
from cocotb.triggers import Timer

@cocotb.test()
async def passthrough_smoke(dut):
    dut._log.info("Placeholder smoke: check input 0 and 1")
    passed = []
    for value in (0, 1):
        dut.din_i.value = value
        await Timer(10, unit="ns")
        actual = int(dut.dout_o.value)
        dut._log.info("din=%d expected=%d actual=%d", value, value, actual)
        assert actual == value
        passed.append(value)
    if os.getenv("FUNCTIONAL_COVERAGE"):
        out = Path(os.environ["PROJECT_ROOT"]) / "sim/results" / os.environ["RESULT_SCOPE"]
        out.mkdir(parents=True, exist_ok=True)
        (out / "coverage.json").write_text(json.dumps({"hit_bins": len(passed), "total_bins": 2, "bins": passed}) + "\n")
        (out / "coverage.md").write_text("# Placeholder functional coverage\n\nHit: 2/2\n")
