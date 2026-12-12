#!/usr/bin/env python3
"""
Wrap the digital core with a scan-isolation block.

With no arguments, generate the three MPW modules in the project's hdl/top
from its default interface workbook. Use -i FILE to select a different workbook,
--check to inspect it, or --preview-dir DIR to write a separate preview.
Pass --legacy to use the older pre-generated-stub flow described below.

Auto-discovers the core stub in outputs/:
    * outputs/dig_top.sv  is always the analog/digital boundary wrapper.
    * outputs/<core>.sv   is any other interface-generated module in outputs/.
      (e.g. core_top.sv, dig_core.sv, ...)

Rewrites:
    outputs/dig_top.sv    -> structural top: u_scan_ctrl + u_<core> (no assigns)
    outputs/scan_ctrl.sv  -> the scan-handling module

Scan behaviour (A2D_SCAN_MODE_VDD5V == 1 at dig_top):
  * every functional input is driven to its defined scan-safe level before
    entering the core, EXCEPT the scan controls/data (A2D_SCAN_RST_N_VDD5V/A2D_SCAN_CLK_VDD5V/
    A2D_SCAN_MODE_VDD5V/A2D_SCAN_EN_VDD5V/A2D_SCAN_FAST_VDD5V/A2D_SCAN_DI0_VDD5V) which pass straight through so the scan chain can
    operate;
  * every core output is blocked to 0 before leaving to the analog pads.
  * D2A_SCAN_DO0_VDD5V bypasses the functional output isolation so scan shifting is
    observable at the top boundary.

Re-run flow after editing the interface Excel:
    make reg-all                 # regenerate flat stubs, then auto-wrap
    make top-scan                # only re-wrap
"""

import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent.resolve()
DOC_DIR = SCRIPT_DIR.parent
OUTPUTS_DIR = DOC_DIR / "outputs"

DIG_SV = OUTPUTS_DIR / "dig_top.sv"
SCAN_SV = OUTPUTS_DIR / "scan_ctrl.sv"
SCAN_MODULE = "scan_ctrl"
SCAN_INST = "u_scan_ctrl"

# Top-level scan pins follow the physical A2D/D2A VDD5V naming convention.
# Core scan ports stay lower-case snake_case and bypass functional isolation.
SCAN_INPUT_PORT_MAP = {
    "i_scan_mode":  "A2D_SCAN_MODE_VDD5V",
    "i_scan_clk":   "A2D_SCAN_CLK_VDD5V",
    "i_scan_rst_n": "A2D_SCAN_RST_N_VDD5V",
    "i_scan_en":    "A2D_SCAN_EN_VDD5V",
    "i_scan_fast":  "A2D_SCAN_FAST_VDD5V",
    "i_scan_di0":   "A2D_SCAN_DI0_VDD5V",
}
SCAN_OUTPUT_PORT_MAP = {
    "o_scan_do0": "D2A_SCAN_DO0_VDD5V",
}
SCAN_INPUT_PORTS = set(SCAN_INPUT_PORT_MAP.values())
SCAN_CORE_INPUT_PORTS = set(SCAN_INPUT_PORT_MAP.keys())
SCAN_OUTPUT_PORTS = set(SCAN_OUTPUT_PORT_MAP.values())
SCAN_CORE_OUTPUT_PORTS = set(SCAN_OUTPUT_PORT_MAP.keys())
SCAN_MODE_PAD = SCAN_INPUT_PORT_MAP["i_scan_mode"]

PORT_RE = re.compile(
    r"^(input|output|inout)\s+logic\s*(\[[0-9:]+\])?\s*([A-Za-z0-9_]+)\s*,?\s*(//.*)?$"
)


def find_core_module():
    """Find the core SV file in outputs/: any generated top module except dig_top.

    Returns (core_module_name, core_instance_name, core_sv_path).
    """
    if not DIG_SV.exists():
        raise FileNotFoundError(f"boundary stub not found: {DIG_SV}")

    dig_module = parse_module_name(DIG_SV)
    candidates = []
    for path in OUTPUTS_DIR.glob("*.sv"):
        if path.name in (DIG_SV.name, SCAN_SV.name):
            continue
        mod = parse_module_name(path)
        if mod:
            candidates.append((mod, path))
    if not candidates:
        raise FileNotFoundError(
            f"no core module found in {OUTPUTS_DIR} (looking for any *.sv except {DIG_SV.name} and {SCAN_SV.name})"
        )
    if len(candidates) > 1:
        # Prefer one matching "core" or "dig_core" naming; otherwise error out.
        for prefer in ("dig_core", "core"):
            for mod, path in candidates:
                if prefer in mod:
                    return mod, f"u_{mod}", path
        names = ", ".join(sorted(m for m, _ in candidates))
        raise RuntimeError(f"multiple candidate core modules found: {names}. Please keep only one core SV in {OUTPUTS_DIR}.")
    mod, path = candidates[0]
    return mod, f"u_{mod}", path


def parse_module_name(path):
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^\s*module\s+([A-Za-z0-9_]+)(?:\s*#\s*\(.*?\))?\s*\(", text, re.M | re.S)
    return m.group(1) if m else None


def parse_ports(path):
    """Return ordered, de-duplicated port dicts from a module header."""
    text = path.read_text(encoding="utf-8")
    m = re.search(r"module\s+\w+(?:\s*#\s*\(.*?\))?\s*\((.*?)\)\s*;", text, re.S)
    if not m:
        raise ValueError(f"no module header found in {path}")
    ports, seen = [], set()
    for line in m.group(1).splitlines():
        mm = PORT_RE.match(line.strip())
        if not mm:
            continue
        d, w, n, c = mm.group(1), mm.group(2) or "", mm.group(3), mm.group(4) or ""
        if n in seen:
            continue
        seen.add(n)
        ports.append({"dir": d, "width": w, "name": n, "comment": c.strip()})
    return ports


def core_base(n):
    return n[2:] if n[:2] in ("i_", "o_") else n


def dig_base(n):
    m = re.match(r"(A2D|D2A)_(.+)_VDD5V$", n)
    return m.group(2).lower() if m else n.lower()


def decl_line(p, name_w):
    dirw = f"{p['dir']:6s} logic"
    body = f"    {dirw} {p['width']:12s} {p['name']:{name_w}s}"
    return body


def render_ports(ports):
    """Render an aligned SV port list (trailing commas except last)."""
    name_w = max((len(p["name"]) for p in ports), default=0)
    out = []
    for i, p in enumerate(ports):
        last = i == len(ports) - 1
        line = decl_line(p, name_w)
        if p["comment"]:
            sep = " " if last else ","
            out.append(f"{line}{sep}{p['comment']}")
        else:
            out.append(f"{line}{'' if last else ','}")
    return out


def render_conns(conns):
    """Render aligned `.port (signal)` instance connections."""
    pw = max((len(p) for p, _ in conns), default=0)
    sw = max((len(s) for _, s in conns), default=0)
    out = []
    for i, (p, s) in enumerate(conns):
        last = i == len(conns) - 1
        out.append(f"        .{p:{pw}s} ({s}){'' if last else ','}")
    return out


def scan_safe_input_value(base):
    """Return the scan-isolation value matching the current dig_top policy."""
    active_high_normal = {
        "pad_ssy",
        "pad_rst_n",
        "pad_dis5_10_n",
        "pad_abe_n",
        "pad_delayin_n",
        "pad_delayin_out1516_n",
        "rvd",
        "vdd_ov",
        "vdd_uv",
        "ubat_ov",
    }
    return "'1" if base in active_high_normal else "'0"


def build_scan_ctrl(iso_inputs, dig_outputs):
    """iso_inputs / dig_outputs: list of {base,width,comment,name(pad)}."""
    ports = [{"dir": "input", "width": "", "name": "scan_mode",
              "comment": "// 1: scan/test mode -> isolate inputs & block outputs"}]
    for p in iso_inputs:
        ports.append({"dir": "input", "width": p["width"],
                      "name": f"in_{p['base']}_pad", "comment": p["comment"]})
        ports.append({"dir": "output", "width": p["width"],
                      "name": f"in_{p['base']}_core", "comment": ""})
    for p in dig_outputs:
        ports.append({"dir": "input", "width": p["width"],
                      "name": f"out_{p['base']}_core", "comment": p["comment"]})
        ports.append({"dir": "output", "width": p["width"],
                      "name": f"out_{p['base']}_pad", "comment": ""})

    lines = ["`timescale 1ns/10ps",
             "// -----------------------------------------------------------------------------",
             "// scan_ctrl : analog-boundary scan isolation",
             "//   scan_mode=1 -> functional inputs driven to their scan-safe values before the core,",
             "//                  all core outputs blocked to 0 before the pads.",
             "//   DFT ports (A2D_SCAN_CLK_VDD5V/A2D_SCAN_RST_N_VDD5V/A2D_SCAN_MODE_VDD5V/A2D_SCAN_EN_VDD5V/A2D_SCAN_FAST_VDD5V/A2D_SCAN_DI0_VDD5V)",
             "//   are NOT",
             "//   routed through this block; dig_top passes them straight to the core.",
             "// -----------------------------------------------------------------------------",
             f"module {SCAN_MODULE} ("]
    lines += render_ports(ports)
    lines += [");", ""]
    # Align every LHS on a common width so all '=' line up across the file.
    lhs_w = max([len(f"in_{p['base']}_core") for p in iso_inputs]
                + [len(f"out_{p['base']}_pad") for p in dig_outputs], default=0)
    lines.append("    // ---- input isolation: core sees its scan-safe value while scan_mode is asserted ----")
    for p in iso_inputs:
        lhs = f"in_{p['base']}_core"
        safe = scan_safe_input_value(p["base"])
        lines.append(f"    assign {lhs:{lhs_w}s} = scan_mode ? {safe} : in_{p['base']}_pad;")
    lines.append("")
    lines.append("    // ---- output blocking: pads held at 0 while scan_mode is asserted ----")
    for p in dig_outputs:
        lhs = f"out_{p['base']}_pad"
        lines.append(f"    assign {lhs:{lhs_w}s} = scan_mode ? '0 : out_{p['base']}_core;")
    lines += ["", f"endmodule // {SCAN_MODULE}", ""]
    return "\n".join(lines)


def build_dig_top(dig_ports, core_module, core_inst, core_in, core_out, iso_inputs, dig_outputs):
    core_in_bases = {core_base(p["name"]) for p in core_in}
    core_out_by_base = {core_base(p["name"]): p for p in core_out}
    dig_out_bases = {p["base"] for p in dig_outputs}

    matched_out = {b for b in core_out_by_base if b in dig_out_bases}

    lines = ["`timescale 1ns/10ps",
             "// -----------------------------------------------------------------------------",
             "// dig_top : structural boundary wrapper",
             f"//   {SCAN_INST}  - scan isolation (inputs) / blocking (outputs)",
             f"//   {core_inst}  - digital core ({core_module})",
             "// -----------------------------------------------------------------------------",
             "module dig_top ("]
    lines += render_ports(dig_ports)
    lines += [");", ""]

    # internal nets
    lines.append("    // core input nets (post scan-isolation)")
    nw = max((len(p["base"]) for p in iso_inputs), default=0)
    for p in iso_inputs:
        w = p["width"]
        lines.append(f"    logic {w:12s} w_ci_{p['base']:{nw}s};")
    lines.append("")
    lines.append("    // core output nets (pre scan-block)")
    ow = max((len(b) for b in matched_out), default=0)
    for p in core_out:
        b = core_base(p["name"])
        if b in matched_out:
            lines.append(f"    logic {p['width']:12s} w_co_{b:{ow}s};")
    lines.append("")

    # scan_ctrl instance
    lines.append(f"    {SCAN_MODULE} {SCAN_INST} (")
    conns = [("scan_mode", SCAN_MODE_PAD)]
    for p in iso_inputs:
        conns.append((f"in_{p['base']}_pad", p["name"]))
        conns.append((f"in_{p['base']}_core", f"w_ci_{p['base']}"))
    for p in dig_outputs:
        b = p["base"]
        src = f"w_co_{b}" if b in matched_out else "'0"
        conns.append((f"out_{b}_core", src))
        conns.append((f"out_{b}_pad", p["name"]))
    lines += render_conns(conns)
    lines += ["    );", ""]

    # core instance
    lines.append(f"    {core_module} {core_inst} (")
    conns = []
    for p in core_in:
        b = core_base(p["name"])
        if p["name"] in SCAN_CORE_INPUT_PORTS:
            conns.append((p["name"], SCAN_INPUT_PORT_MAP[p["name"]]))
        else:
            conns.append((p["name"], f"w_ci_{b}"))
    for p in core_out:
        b = core_base(p["name"])
        if p["name"] in SCAN_CORE_OUTPUT_PORTS:
            conns.append((p["name"], SCAN_OUTPUT_PORT_MAP[p["name"]]))
        else:
            conns.append((p["name"], f"w_co_{b}" if b in matched_out else ""))  # open if no pad
    lines += render_conns(conns)
    lines += ["    );", "", "endmodule // dig_top", ""]
    return "\n".join(lines)


def main():
    # capture raw (pre-dedup) ports BEFORE dig_top.sv is overwritten
    dig_raw = parse_raw(DIG_SV)
    core_module, core_inst, core_sv = find_core_module()
    core_raw = parse_raw(core_sv)

    core = parse_ports(core_sv)
    dig = parse_ports(DIG_SV)

    core_in = [p for p in core if p["dir"] == "input"]
    core_out = [p for p in core if p["dir"] == "output"]
    dig_in = [p for p in dig if p["dir"] == "input"]
    dig_out = [p for p in dig if p["dir"] == "output"]

    # Functional inputs to isolate; DFT ports pass around scan_ctrl.
    iso_inputs = []
    for p in dig_in:
        b = dig_base(p["name"])
        if p["name"] in SCAN_INPUT_PORTS:
            continue
        iso_inputs.append({"base": b, "width": p["width"],
                           "comment": p["comment"], "name": p["name"]})
    dig_outputs = [{"base": dig_base(p["name"]), "width": p["width"],
                    "comment": p["comment"], "name": p["name"]}
                   for p in dig_out if p["name"] not in SCAN_OUTPUT_PORTS]

    SCAN_SV.write_text(build_scan_ctrl(iso_inputs, dig_outputs), encoding="utf-8")
    DIG_SV.write_text(build_dig_top(dig, core_module, core_inst, core_in, core_out,
                                    iso_inputs, dig_outputs), encoding="utf-8")

    # ---- mismatch report ----
    core_out_bases = {core_base(p["name"]): p for p in core_out}
    dig_out_bases = {dig_base(p["name"]): p for p in dig_out}
    orphan_pads = [dig_out_bases[b] for b in dig_out_bases if b not in core_out_bases]
    core_only = [core_out_bases[b] for b in core_out_bases if b not in dig_out_bases]

    def dups(ports):
        seen, d = set(), []
        for p in ports:
            if p["name"] in seen and p["name"] not in {x["name"] for x in d}:
                d.append(p)
            seen.add(p["name"])
        return d

    print(f"Wrote {SCAN_SV.relative_to(DOC_DIR)}")
    print(f"Wrote {DIG_SV.relative_to(DOC_DIR)}")
    print(f"Core module used: {core_module} ({core_inst}) from {core_sv.relative_to(DOC_DIR)}")
    print(f"\nInputs isolated : {len(iso_inputs)}  (pass-through: {sorted(SCAN_INPUT_PORTS)})")
    print(f"Outputs blocked : {len(dig_outputs)}  (pass-through: {sorted(SCAN_OUTPUT_PORTS)})")
    print("\n================ PORT MISMATCHES (fix in interface Excel) ================")
    print(f"\n[1] D2A_* pads with NO driver in {core_module}  ({len(orphan_pads)}) -> tied to 0:")
    for p in orphan_pads:
        print(f"      {p['name']}")
    print(f"\n[2] {core_module} outputs with NO D2A_* pad     ({len(core_only)}) -> left open:")
    for p in core_only:
        print(f"      {p['name']}")
    print(f"\n[3] duplicate port declarations (auto-deduped):")
    print(f"    dig_top : {[p['name'] for p in dups(dig_raw)]}")
    print(f"    {core_module}: {[p['name'] for p in dups(core_raw)]}")


def parse_raw(path):
    """Ports WITHOUT de-dup, to report duplicates."""
    text = path.read_text(encoding="utf-8")
    m = re.search(r"module\s+\w+(?:\s*#\s*\(.*?\))?\s*\((.*?)\)\s*;", text, re.S)
    ports = []
    for line in m.group(1).splitlines():
        mm = PORT_RE.match(line.strip())
        if mm:
            ports.append({"name": mm.group(3)})
    return ports


if __name__ == "__main__":
    if sys.argv[1:] == ["--legacy"]:
        sys.exit(main())
    from gen_mpw_interface import main as workbook_main
    sys.exit(workbook_main())
