"""Generate the MPW interface RTL in the project's hdl/top directory."""

import argparse
import fcntl
import hashlib
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

from openpyxl.utils.exceptions import InvalidFileException

from gen_top import SCAN_HEADERS, read_interface_ports


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_WORKBOOK = PROJECT_ROOT / "doc/outputs/JWQ79803_MPW_analog_digital_interface.xlsx"
DEFAULT_RTL_DIR = PROJECT_ROOT / "hdl/top"
CHECKSUM_PREFIX = b"// MPW interface generator SHA-256: "

# Inputs that bypass scan_ctrl: clocks, resets and the 5 V OTP EHV net.
DIRECT_INPUTS = {
    # 5 V OTP EHV must bypass scan_ctrl and connect only to the OTP macro.
    "i_otp_ehv",
    "i_ate_clk",
    "i_clk28m",
    "i_csn",
    "i_pll_reset_n",
    "i_rst_n",
    "i_scan_clk",
    "i_scan_rst_n",
    "i_sck",
}

# Concise English descriptions of the interface workbook. The workbook remains
# authoritative for integration details, including unresolved scan semantics.
PORT_DESCRIPTIONS = {
    "i_otp_ehv": "5 V OTP EHV: direct to OTP macro only; no 1.8 V cells",
    "i_clk28m": "28 MHz system clock",
    "i_rst_n": "active-low system reset",
    "i_mosi": "SPI serial data from the host",
    "i_sck": "SPI serial clock from the host",
    "i_csn": "SPI chip select, active low",
    "o_miso": "SPI serial data to the host",
    "i_ih1_n": "phase 1 high-side request, active low",
    "i_ih2_n": "phase 2 high-side request, active low",
    "i_ih3_n": "phase 3 high-side request, active low",
    "i_il1": "phase 1 low-side request, active high",
    "i_il2": "phase 2 low-side request, active high",
    "i_il3": "phase 3 low-side request, active high",
    "o_gh1": "phase 1 high-side gate command",
    "o_gh2": "phase 2 high-side gate command",
    "o_gh3": "phase 3 high-side gate command",
    "o_gl1": "phase 1 low-side gate command",
    "o_gl2": "phase 2 low-side gate command",
    "o_gl3": "phase 3 low-side gate command",
    "i_dadc_init_done": "ADC initialization complete, one bit per channel",
    "i_dadc_conv_end": "ADC conversion complete and data valid, one bit per channel",
    "i_dadc_data_out1": "channel 1 ADC result, MSB is sign",
    "i_dadc_data_out2": "channel 2 ADC result, MSB is sign",
    "i_dadc_data_out3": "channel 3 ADC result, MSB is sign",
    "o_dadc_en": "ADC enable, one bit per channel",
    "o_dadc_clk": "analog differential ADC clock, typical 28 MHz",
    "o_dadc_en_conv": "ADC conversion enable, one bit per channel",
    "o_dadc_reset_n": "analog ADC reset, active low, one bit per channel",
    "o_dadc_sar_steps": "SAR comparison count, shared by the three channels",
    "o_dadc_hsvds": "ADC sample selection per channel: 0 low-side, 1 high-side",
    "o_dadc_sense_en": "ADC input switch enable, active high per channel",
    "o_dadc_sel_vdhx": "shared sample node selection: 0 VDHP, 1 VDHX",
    "o_dadc_comp_mode": "per-channel mode: 0 ADC conversion, 1 VDS threshold comparison",
    "o_dadc_comp_vth1": "channel 1 comparison threshold from registers",
    "o_dadc_comp_vth2": "channel 2 comparison threshold from registers",
    "o_dadc_comp_vth3": "channel 3 comparison threshold from registers",
    "o_bypass_adc_ana": "analog differential ADC bypass control",
    "o_reg": "80-bit register interface bus to analog",
    "i_reg": "40-bit register interface bus from analog",
    "i_scan_mode": "active-high latched scan mode returned by analog",
    "i_scan_clk": "scan shift and capture clock",
    "i_scan_rst_n": "active-low scan reset",
    "i_scan_en": "scan enable: 1 shift, 0 capture",
    "i_scan_fast": "active-high latched compressed scan selection from analog",
    "i_scan_di0": "scan chain 0 serial data input",
    "o_scan_do0": "scan chain 0 serial data output",
    "i_factory_test_mode": "active-high factory test authorization from analog",
    "o_scan_mode_out": "scan mode request to analog, user register local 0x22",
    "o_scan_fast_out": "compressed scan request to analog, user register local 0x20",
    "o_en_iddq": "active-high IDDQ measurement preparation request to analog",
    "i_pll_bypass": "PLL bypass indication from analog for OCC test clock control",
    "o_pll_bypass": "PLL bypass control to analog for OCC test",
    "i_pll_reset_n": "active-low PLL reset from analog for OCC test",
    "i_ate_clk": "ATE clock input for OCC test clock path",
}


def module_text(module, purpose, declarations, body):
    lines = [
        "/*=====================================================================",
        "Project    : JWQ79803_MPW",
        f"File       : {module}.sv",
        "Author     : dfxiao",
        "Date       : 2026-11-29",
        f"Function   : {purpose}",
        "Description: Functional interface preview. Scan policy and core implementation are pending.",
        "=======================================================================*/",
        "`timescale 1ns/10ps",
        "",
        f"module {module} #(",
        "    parameter integer UDLY = 1",
        ")(",
    ]
    name_width = max((len(name) for _, _, name, _ in declarations), default=0)
    for index, (direction, packed, name, comment) in enumerate(declarations):
        prefix = f"    {direction:6} logic {packed}"
        separator = "," if index + 1 < len(declarations) else " "
        lines.append(f"{prefix:49}{name:{name_width}}{separator}// {comment}")
    return "\n".join([*lines, ");", "", *body, "", f"endmodule // {module}", ""])


def instance_lines(module, bindings):
    lines = [f"    {module} #(", "        .UDLY ( UDLY )", f"    ) u_{module} ("]
    port_width = max((len(port) for port, _ in bindings), default=0)
    net_width = max((len(net) for _, net in bindings), default=0)
    for index, (port, net) in enumerate(bindings):
        comma = "," if index + 1 < len(bindings) else ""
        lines.append(f"        .{port:{port_width}} ( {net:{net_width}} ){comma}")
    return [*lines, "    );"]


def assign_lines(assignments):
    left_width = max((len(left) for left, _ in assignments), default=0)
    right_width = max((len(right) for _, right in assignments), default=0)
    return [f"    assign {left:{left_width}} = {right:{right_width}};"
            for left, right in assignments]


def render_preview(ports, direct_inputs):
    top_ports, core_ports, scan_ports = [], [], []
    core_bindings, scan_bindings = [], []
    core_defaults, scan_connections, internal_nets = [], [], []
    for port in ports:
        is_input = port.direction == "input"
        direct = port.core in direct_inputs
        description = PORT_DESCRIPTIONS.get(
            port.core, f"interface signal; see workbook row {port.row}"
        )
        top_endpoint = "from analog interface" if is_input else "to analog interface"
        core_neighbor = "dig_top" if direct else "scan_ctrl"
        core_endpoint = f"from {core_neighbor}" if is_input else f"to {core_neighbor}"
        top_ports.append((port.direction, port.packed, port.top, f"{top_endpoint}: {description}"))
        core_ports.append((port.direction, port.packed, port.core, f"{core_endpoint}: {description}"))
        if not is_input:
            core_defaults.append((port.core, "'0"))
        if direct:
            core_bindings.append((port.core, port.top))
            continue

        # Keep the Excel row's top/core pair even when the two names differ completely.
        net = f"w_{port.core}"
        pad_side, core_side = f"pad_{port.core}", f"core_{port.core}"
        reverse = "output" if is_input else "input"
        pad_endpoint = "from dig_top" if is_input else "to dig_top"
        peer_endpoint = "to dig_core" if is_input else "from dig_core"
        scan_ports.append((port.direction, port.packed, pad_side, f"{pad_endpoint}: {description}"))
        scan_ports.append((reverse, port.packed, core_side, f"{peer_endpoint}: {description}"))
        scan_connections.append((core_side, pad_side) if is_input else (pad_side, core_side))
        internal_nets.append((port.packed, net))
        scan_bindings.extend([(pad_side, port.top), (core_side, net)])
        core_bindings.append((port.core, net))

    net_width = max((len(net) for _, net in internal_nets), default=0)
    top_body = [f"    logic {packed:12} {net:{net_width}};" for packed, net in internal_nets]
    top_body.extend(["", *instance_lines("scan_ctrl", scan_bindings), "",
                     *instance_lines("dig_core", core_bindings)])
    core_body = ["    // Placeholder output drives for elaboration only.",
                 *assign_lines(core_defaults)]
    scan_body = ["    // Boundary signals pass through in this functional preview.",
                 *assign_lines(scan_connections)]
    return {
        "dig_core.sv": module_text("dig_core", "Digital core port skeleton", core_ports, core_body),
        "scan_ctrl.sv": module_text("scan_ctrl", "Functional boundary wiring", scan_ports, scan_body),
        "dig_top.sv": module_text("dig_top", "Analog/digital structural top", top_ports, top_body),
    }


def write_preview(directory, files):
    # Publish the three files together. A retry cannot replace a hand-edited module.
    if directory.is_symlink() or (directory.exists() and
                                  (not directory.is_dir() or any(directory.iterdir()))):
        raise ValueError(f"Preview directory must be new or empty: {directory}")
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as staging:
        bundle = Path(staging) / "rtl"
        bundle.mkdir()
        for name, contents in files.items():
            (bundle / name).write_bytes(contents)
        bundle.rename(directory)


def with_checksum(source):
    return source + CHECKSUM_PREFIX + hashlib.sha256(source).hexdigest().encode("ascii") + b"\n"


def write_project_rtl(directory, files):
    directory.mkdir(parents=True, exist_ok=True)
    directory_fd = os.open(directory, os.O_RDONLY)
    try:
        fcntl.flock(directory_fd, fcntl.LOCK_EX)
        updates = {}
        for name, data in files.items():
            target = directory / name
            if target.is_symlink() or (target.exists() and not target.is_file()):
                raise ValueError(f"Expected a regular RTL file: {target}")
            if target.exists():
                existing = target.read_bytes()
                if existing == data:
                    continue
                source, marker, _ = existing.rpartition(CHECKSUM_PREFIX)
                if not marker or with_checksum(source) != existing:
                    raise ValueError(f"Local RTL edits in {target}. Use --preview-dir DIR to compare.")
            updates[name] = data
        if updates:
            with TemporaryDirectory(dir=directory) as scratch:
                for name, data in updates.items():
                    (Path(scratch) / name).write_bytes(data)
                for name in updates:
                    (Path(scratch) / name).replace(directory / name)
        return len(updates)
    finally:
        os.close(directory_fd)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("-i", "--input", default=DEFAULT_WORKBOOK, type=Path,
                     help=f"MPW Excel workbook (default: {DEFAULT_WORKBOOK.name})")
    cli.add_argument("-s", "--sheet", default="interface")
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="report port mapping without writing RTL")
    action.add_argument("--preview-dir", type=Path, help="write three functional SV skeletons to a new or empty directory")
    cli.add_argument("--direct-input", action="append", default=[], metavar="CORE_PORT",
                     help="additional clock/reset input wired directly to the core (repeatable)")
    args = cli.parse_args()
    try:
        ports = read_interface_ports(args.input, args.sheet)
        input_names = {port.core for port in ports if port.direction == "input"}
        extra = set(args.direct_input)
        if extra - input_names:
            raise ValueError("Unknown core input for --direct-input: " + ", ".join(sorted(extra - input_names)))
        direct = (DIRECT_INPUTS & input_names) | extra
        print("Row  Direction  Size  Dig_top name / Dig_core name / Route")
        for port in ports:
            route = "direct" if port.core in direct else "via scan_ctrl"
            print(f"{port.row:3}  {port.direction:9}  {port.width:4}  {port.top}{port.packed} / {port.core} / {route}")
        print(f"{len(ports)} ports ({len(input_names)} inputs, {len(ports) - len(input_names)} outputs)")
        for index, column in enumerate(SCAN_HEADERS):
            filled = sum(port.scan_values[index] is not None for port in ports)
            print(f"{column}: {filled}/{len(ports)} specified")
        print("Functional preview only: no scan-mode source, scan clamps or core functions are generated.")
        if args.check:
            return 0
        files = {name: with_checksum(source.encode("utf-8"))
                 for name, source in render_preview(ports, direct).items()}
        if args.preview_dir is None:
            updated = write_project_rtl(DEFAULT_RTL_DIR, files)
            print(f"{DEFAULT_RTL_DIR}: {updated} of {len(files)} RTL files updated")
        else:
            write_preview(args.preview_dir, files)
            print(f"Wrote dig_top.sv, dig_core.sv and scan_ctrl.sv to {args.preview_dir}")
        return 0
    except (KeyError, OSError, ValueError, BadZipFile, InvalidFileException) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
