#!/usr/bin/env python3
"""Generate the auto RTL and verification collateral from JWQ79803 register XLSX."""

from __future__ import annotations

import argparse
import keyword
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

from gen_rom_dat import parse_int


SV_KEYWORDS = {
    "alias", "always", "and", "assign", "automatic", "begin", "bit", "case",
    "class", "clocking", "const", "default", "do", "else", "end",
    "endcase", "endclass", "endfunction", "endpackage", "endmodule",
    "endtask", "enum", "for", "foreach", "function", "generate", "genvar",
    "if", "import", "input", "int", "interface", "logic", "module", "new",
    "output", "package", "parameter", "reg", "return", "task", "typedef",
    "wire",
}

WRITE_TYPES = {"RW", "RMW"}
CLEAR_WRITE_TYPES = {"RWC", "W1C", "RCW"}
READ_CLEAR_TYPES = {"RC"}
READ_ONLY_TYPES = {"R", "RO"}


@dataclass
class Field:
    name: str
    raw_name: str
    reg_name: str
    addr: int
    low: int
    high: int
    width: int
    access: str
    reset: int
    ports_output: bool
    description: str
    reserved: bool

    @property
    def mask(self) -> int:
        return ((1 << self.width) - 1) << self.low

    @property
    def slice(self) -> str:
        if self.width == 1:
            return f"[{self.low}]"
        return f"[{self.high}:{self.low}]"


@dataclass
class Register:
    name: str
    raw_name: str
    addr: int
    reset: int
    description: str = ""
    fields: list[Field] = field(default_factory=list)


def sv_ident(value: object, used: set[str] | None = None) -> str:
    text = re.sub(r"[^0-9A-Za-z_]+", "_", str(value or "").strip())
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text).lower()
    text = re.sub(r"_+", "_", text).strip("_")
    if not text:
        text = "item"
    if text[0].isdigit():
        text = f"f_{text}"
    if text in SV_KEYWORDS or keyword.iskeyword(text):
        text = f"{text}_field"
    if used is None:
        return text
    base = text
    idx = 1
    while text in used:
        idx += 1
        text = f"{base}_{idx}"
    used.add(text)
    return text


def parse_reset(value: object, width: int) -> int:
    if value is None:
        return 0
    text = str(value).strip()
    if not text:
        return 0
    match = re.match(r"(?i)^(\d+)'([bdh])([0-9a-f_xz]+)$", text)
    if match:
        radix = {"b": 2, "d": 10, "h": 16}[match.group(2).lower()]
        digits = match.group(3).replace("_", "").replace("x", "0").replace("z", "0")
        return int(digits, radix) & ((1 << width) - 1)
    parsed = parse_int(text)
    return 0 if parsed is None else parsed & ((1 << width) - 1)


def parse_yes(value: object) -> bool:
    return str(value or "").strip().lower() in {"yes", "y", "true", "1"}


def is_reserved(name: str, description: str) -> bool:
    text = f"{name} {description}".lower()
    return "rsv" in text or "reserved" in text


def ascii_text(value: object) -> str:
    return str(value or "").replace("\r", " ").replace("\n", " ").encode("ascii", "ignore").decode("ascii")


def read_model(path: Path) -> list[Register]:
    wb = load_workbook(path, data_only=True, read_only=True)
    ws = wb["IPREGMAP_rel1.0.0"]
    rows = ws.iter_rows(min_row=2, max_col=15, values_only=True)
    regs: dict[int, Register] = {}
    used_fields: set[str] = set()
    for row in rows:
        raw_name, raw_reg, bit_pos, size, _bit_range, _field_range, access, _ip_access, reset_all, _reset_bin, _reset_bit_bin, addr_value, reset_value, ports_output, desc = row
        if raw_name is None or raw_reg is None or addr_value is None:
            continue
        addr = int(parse_int(addr_value) or 0) & 0xFF
        width = int(size)
        low = int(bit_pos)
        high = low + width - 1
        reg_name = sv_ident(raw_reg)
        field_base = sv_ident(raw_name)
        if field_base == reg_name:
            field_base = f"{field_base}_field"
        field_name = sv_ident(field_base, used_fields)
        reg_reset = parse_reset(reset_all, 8)
        description = ascii_text(desc)
        regs.setdefault(
            addr,
            Register(
                name=reg_name,
                raw_name=str(raw_reg),
                addr=addr,
                reset=reg_reset,
                description=description,
            ),
        )
        regs[addr].fields.append(
            Field(
                name=field_name,
                raw_name=str(raw_name),
                reg_name=reg_name,
                addr=addr,
                low=low,
                high=high,
                width=width,
                access=str(access or "").strip().upper(),
                reset=parse_reset(reset_value, width),
                ports_output=parse_yes(ports_output),
                description=description,
                reserved=is_reserved(str(raw_name), description),
            )
        )
    result = [regs[addr] for addr in sorted(regs)]
    for reg in result:
        reg.fields.sort(key=lambda item: (-item.high, item.low, item.name))
    return result


def header(file_name: str, function: str, description: str) -> str:
    return f"""/*=====================================================================
Project    : jwq79083
File       : {file_name}
Author     : dfxiao
Date       : 2026-07-06
Function   : {function}
Description: {description}
=======================================================================*/
`timescale 1ns/10ps

"""


def width_decl(width: int) -> str:
    return "       " if width == 1 else f"[{width - 1:>2}:0]"


def sv_lit(width: int, value: int) -> str:
    digits = max(1, (width + 3) // 4)
    return f"{width}'h{value & ((1 << width) - 1):0{digits}X}"


def reg_write_expr(reg: Register) -> str:
    pieces: list[str] = []
    for bit in range(7, -1, -1):
        field = next((f for f in reg.fields if f.low <= bit <= f.high), None)
        if field is None or field.reserved or field.access in READ_ONLY_TYPES or field.access in READ_CLEAR_TYPES:
            pieces.append(f"{reg.name}_reg[{bit}]")
        elif field.access in CLEAR_WRITE_TYPES:
            pieces.append(f"{reg.name}_reg[{bit}] & ~wr_data[{bit}]")
        elif field.access in WRITE_TYPES:
            pieces.append(f"wr_data[{bit}]")
        else:
            pieces.append(f"{reg.name}_reg[{bit}]")
    return "{" + ", ".join(pieces) + "}"


def has_writable(reg: Register) -> bool:
    return any((not f.reserved) and (f.access in WRITE_TYPES or f.access in CLEAR_WRITE_TYPES) for f in reg.fields)


def has_read_clear(reg: Register) -> bool:
    return any(f.access in READ_CLEAR_TYPES for f in reg.fields)


def read_clear_expr(reg: Register) -> str:
    pieces: list[str] = []
    for bit in range(7, -1, -1):
        field = next((f for f in reg.fields if f.low <= bit <= f.high), None)
        if field is not None and field.access in READ_CLEAR_TYPES:
            pieces.append("1'b0")
        else:
            pieces.append(f"{reg.name}_reg[{bit}]")
    return "{" + ", ".join(pieces) + "}"


def generate_bank(module: str, file_name: str, regs: list[Register]) -> str:
    port_fields = [f for r in regs for f in r.fields if f.ports_output]
    lines: list[str] = []
    lines.append(header(file_name, f"{module} register bank", "Generated zero-wait 8-bit register bank with explicit field decode.").rstrip())
    lines.append(f"module {module} #(")
    lines.append("    parameter int UDLY = 1")
    lines.append(") (")
    lines.append("    input  logic                                  sys_clk,")
    lines.append("    input  logic                                  rst_n,")
    lines.append("           asic_cfg_reg_if.slave                  reg_bus" + ("," if port_fields else ""))
    for idx, field_item in enumerate(port_fields):
        comma = "," if idx != len(port_fields) - 1 else ""
        lines.append(f"    output logic {width_decl(field_item.width)}                          {field_item.name}_o{comma} // 0x{field_item.addr:02X} {field_item.access}")
    lines.append(");")
    for reg in regs:
        lines.append(f"    localparam logic [7:0] ADDR_{reg.name.upper():<32} = 8'h{reg.addr:02X};")
    lines.append("")
    lines.append("    wire        wr_en   = reg_bus.reg_req && reg_bus.reg_write;")
    lines.append("    wire        rd_en   = reg_bus.reg_req && !reg_bus.reg_write;")
    lines.append("    wire  [7:0] wr_addr = reg_bus.reg_addr;")
    lines.append("    wire  [7:0] rd_addr = reg_bus.reg_addr;")
    lines.append("    wire  [7:0] wr_data = reg_bus.reg_wdata;")
    lines.append("    logic       valid_addr;")
    lines.append("    logic       writeable_addr;")
    lines.append("")
    for reg in regs:
        lines.append(f"    logic [7:0] {reg.name}_reg;")
    lines.append("")
    for reg in regs:
        for field_item in reg.fields:
            lines.append(f"    wire {width_decl(field_item.width)} {field_item.name}_reg;")
    lines.append("")
    for reg in regs:
        lines.append(f"    wire        {reg.name}_wr = (wr_addr == ADDR_{reg.name.upper()}) && wr_en;")
    for reg in regs:
        if has_read_clear(reg):
            lines.append(f"    wire        {reg.name}_rd = (rd_addr == ADDR_{reg.name.upper()}) && rd_en;")
    lines.append("")
    for reg in regs:
        lines.append(f"    //////////////{reg.name} register block///////////////")
        lines.append("    /*")
        lines.append(f"    type: mixed; addr:0x{reg.addr:02X}; reset:8'h{reg.reset:02X}")
        if reg.description:
            lines.append(f"    {reg.description[:100]}")
        lines.append("    */")
        lines.append(f"    always_ff @(posedge sys_clk or negedge rst_n) begin : H{reg.addr:02X}_{reg.name.upper()}_REG")
        lines.append("        if (!rst_n) begin")
        lines.append(f"            {reg.name}_reg <= #UDLY 8'h{reg.reset:02X};")
        if has_read_clear(reg):
            lines.append(f"        end else if ({reg.name}_rd) begin")
            lines.append(f"            {reg.name}_reg <= #UDLY {read_clear_expr(reg)};")
        if has_writable(reg):
            lines.append(f"        end else if ({reg.name}_wr) begin")
            lines.append(f"            {reg.name}_reg <= #UDLY {reg_write_expr(reg)};")
        lines.append("        end")
        lines.append("    end")
        lines.append("")
    lines.append("    // Register field decode assignment logic.")
    for reg in regs:
        for field_item in reg.fields:
            lines.append(f"    assign {field_item.name}_reg = {reg.name}_reg{field_item.slice}; // 0x{reg.addr:02X}")
    lines.append("")
    lines.append("    // Register output assignment logic.")
    for field_item in port_fields:
        lines.append(f"    assign {field_item.name}_o = {field_item.name}_reg; // 0x{field_item.addr:02X}")
    lines.append("")
    lines.append("    always_comb begin : BLOCK_ADDR_ATTR_DECODE")
    lines.append("        valid_addr = 1'b0;")
    lines.append("        writeable_addr = 1'b0;")
    lines.append("        unique case (reg_bus.reg_addr)")
    for reg in regs:
        lines.append(f"            ADDR_{reg.name.upper()}: begin")
        lines.append("                valid_addr = 1'b1;")
        writeable_value = "1'b1" if has_writable(reg) else "1'b0"
        lines.append(f"                writeable_addr = {writeable_value};")
        lines.append("            end")
    lines.append("            default: begin")
    lines.append("                valid_addr = 1'b0;")
    lines.append("                writeable_addr = 1'b0;")
    lines.append("            end")
    lines.append("        endcase")
    lines.append("    end")
    lines.append("")
    lines.append("    always_comb begin : BLOCK_READ_MUX")
    lines.append("        reg_bus.reg_rdata = 8'h00;")
    lines.append("        if (rd_en) begin")
    lines.append("            unique case (rd_addr)")
    for reg in regs:
        lines.append(f"                ADDR_{reg.name.upper()}: reg_bus.reg_rdata = {reg.name}_reg;")
    lines.append("                default: reg_bus.reg_rdata = 8'h00;")
    lines.append("            endcase")
    lines.append("        end")
    lines.append("    end")
    lines.append("")
    lines.append("    assign reg_bus.reg_ready = reg_bus.reg_req;")
    lines.append("    assign reg_bus.reg_error = reg_bus.reg_req && (!valid_addr || (reg_bus.reg_write && !writeable_addr));")
    lines.append("endmodule")
    lines.append("")
    return "\n".join(lines)


def generate_pkg(package: str, class_name: str, regs: list[Register]) -> str:
    fields = [f for r in regs for f in r.fields]
    lines = [f"package {package};", "    localparam int REG_MAP_DEPTH = 256;", "    typedef bit [7:0] reg_data_map_t [0:REG_MAP_DEPTH-1];", "    typedef bit       reg_valid_map_t [0:REG_MAP_DEPTH-1];", "", f"    class {class_name};", "        reg_data_map_t  mirror;", "        reg_valid_map_t dirty;", "        reg_valid_map_t valid;", "", "        function new();", "            reset();", "        endfunction", "", "        function void reset();", "            foreach (mirror[i]) begin", "                mirror[i] = 8'h00;", "                dirty[i] = 1'b0;", "                valid[i] = 1'b0;", "            end"]
    for reg in regs:
        lines.append(f"            mirror[8'h{reg.addr:02X}] = 8'h{reg.reset:02X}; // {reg.name}")
        lines.append(f"            valid[8'h{reg.addr:02X}] = 1'b1;")
    lines += ["        endfunction", ""]
    for field_item in fields:
        if field_item.access in WRITE_TYPES and not field_item.reserved:
            arg = "bit value" if field_item.width == 1 else f"bit [{field_item.width - 1}:0] value"
            lines.append(f"        function void set_{field_item.name}({arg}); // 0x{field_item.addr:02X}{field_item.slice}")
            lines.append(f"            mirror[8'h{field_item.addr:02X}]{field_item.slice} = value;")
            lines.append(f"            dirty[8'h{field_item.addr:02X}] = 1'b1;")
            lines.append("        endfunction")
            lines.append("")
    lines += [
        "        task automatic build_modified_writes(output reg_data_map_t data, output reg_valid_map_t wr_valid);",
        "            foreach (data[i]) begin",
        "                data[i] = mirror[i];",
        "                wr_valid[i] = dirty[i];",
        "            end",
        "        endtask",
        "    endclass",
        "endpackage",
        "",
    ]
    return "\n".join(lines)


def generate_reg_top(user_regs: list[Register], chip_regs: list[Register]) -> str:
    user_ports = [f for r in user_regs for f in r.fields if f.ports_output]
    lines = [header("reg_top.sv", "Top-level register bank decoder", "Splits the SPI register bus between 79803 and user register banks.").rstrip(), "module reg_top #(", "    parameter int UDLY = 1", ") (", "    input  logic                                  sys_clk,", "    input  logic                                  rst_n,", "           asic_cfg_reg_if.slave                  reg_bus" + ("," if user_ports else "")]
    for idx, field_item in enumerate(user_ports):
        comma = "," if idx != len(user_ports) - 1 else ""
        lines.append(f"    output logic {width_decl(field_item.width)}                          {field_item.name}_o{comma}")
    lines += [
        ");",
        "    logic user_sel;",
        "    logic chip_sel;",
        "",
        "    asic_cfg_reg_if u_user_reg_if (.clk(sys_clk), .rst_n(rst_n));",
        "    asic_cfg_reg_if u_chip_reg_if (.clk(sys_clk), .rst_n(rst_n));",
        "",
        "    always_comb begin : BLOCK_BANK_SELECT",
        "        user_sel = 1'b0;",
        "        chip_sel = 1'b0;",
        "        unique case (reg_bus.reg_addr)",
    ]
    for reg in user_regs:
        lines.append(f"            8'h{reg.addr:02X}: user_sel = 1'b1;")
    lines += [
        "            default: user_sel = 1'b0;",
        "        endcase",
        "        unique case (reg_bus.reg_addr)",
    ]
    for reg in chip_regs:
        lines.append(f"            8'h{reg.addr:02X}: chip_sel = 1'b1;")
    lines += [
        "            default: chip_sel = 1'b0;",
        "        endcase",
        "    end",
        "",
        "    assign u_user_reg_if.reg_req = reg_bus.reg_req && user_sel;",
        "    assign u_user_reg_if.reg_write = reg_bus.reg_write;",
        "    assign u_user_reg_if.reg_addr = reg_bus.reg_addr;",
        "    assign u_user_reg_if.reg_wdata = reg_bus.reg_wdata;",
        "    assign u_chip_reg_if.reg_req = reg_bus.reg_req && chip_sel;",
        "    assign u_chip_reg_if.reg_write = reg_bus.reg_write;",
        "    assign u_chip_reg_if.reg_addr = reg_bus.reg_addr;",
        "    assign u_chip_reg_if.reg_wdata = reg_bus.reg_wdata;",
        "",
        "    assign reg_bus.reg_rdata = user_sel ? u_user_reg_if.reg_rdata :",
        "                            chip_sel ? u_chip_reg_if.reg_rdata : 8'h00;",
        "    assign reg_bus.reg_ready = user_sel ? u_user_reg_if.reg_ready :",
        "                            chip_sel ? u_chip_reg_if.reg_ready : reg_bus.reg_req;",
        "    assign reg_bus.reg_error = user_sel ? u_user_reg_if.reg_error :",
        "                            chip_sel ? u_chip_reg_if.reg_error : reg_bus.reg_req;",
        "",
        "    reg_79803_bank #(.UDLY(UDLY)) u_reg_79803_bank (",
        "        .sys_clk(sys_clk),",
        "        .rst_n(rst_n),",
        "        .reg_bus(u_chip_reg_if.slave)",
        "    );",
        "",
        "    reg_user_bank #(.UDLY(UDLY)) u_reg_user_bank (",
        "        .sys_clk(sys_clk),",
        "        .rst_n(rst_n),",
        "        .reg_bus(u_user_reg_if.slave)" + ("," if user_ports else ""),
    ]
    for idx, field_item in enumerate(user_ports):
        comma = "," if idx != len(user_ports) - 1 else ""
        lines.append(f"        .{field_item.name}_o({field_item.name}_o){comma}")
    lines += ["    );", "endmodule", ""]
    return "\n".join(lines)


def copy_existing(src_root: Path, out: Path) -> None:
    copies = {
        "rtl/common/asic_cfg_reg_if.sv": "rtl/common/asic_cfg_reg_if.sv",
        "rtl/common/spi_frame_pkg.sv": "rtl/common/spi_frame_pkg.sv",
        "rtl/spi/spi_capture.sv": "rtl/spi/spi_capture.sv",
        "rtl/spi/spi_core.sv": "rtl/spi/spi_core.sv",
        "sim/sv/vip/spi_master_phy.sv": "sim/sv/vip/spi_master_phy.sv",
        "sim/sv/vip/spi_frame_bfm.sv": "sim/sv/vip/spi_frame_bfm.sv",
        "sim/sv/patterns/pattern_base.sv": "sim/sv/patterns/pattern_base.sv",
        "sim/sv/dig_top_system_tb.sv": "sim/sv/dig_top_system_tb.sv",
        "sim/cocotb/test_dig_top_module.py": "sim/cocotb/test_dig_top_module.py",
        "sim/cocotb/Makefile.cocotb": "sim/cocotb/Makefile.cocotb",
    }
    for src, dst in copies.items():
        target = out / dst
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src_root / src, target)


def generate_dig_top(user_regs: list[Register]) -> str:
    user_ports = [f for r in user_regs for f in r.fields if f.ports_output]
    lines = [header("dig_top.sv", "Top level SPI register wrapper", "4-wire SPI frontdoor with pipelined read response into generated register banks.").rstrip(), "module dig_top (", "    input  logic         sys_clk,", "    input  logic         rst_n,", "    input  logic         spi_csn_i,", "    input  logic         spi_sclk_i,", "    input  logic         spi_mosi_i,", "    output logic         spi_miso_o" + ("," if user_ports else "")]
    for idx, field_item in enumerate(user_ports):
        comma = "," if idx != len(user_ports) - 1 else ""
        lines.append(f"    output logic {width_decl(field_item.width)} {field_item.name}_o{comma}")
    lines += [
        ");",
        "    logic        frame_done;",
        "    logic [23:0] frame_data;",
        "    logic [ 5:0] sclk_count;",
        "    logic        spi_timeout;",
        "    logic [23:0] miso_frame;",
        "    logic [ 7:0] spi_status;",
        "    logic        err_frame;",
        "    logic        err_timeout;",
        "    logic        err_crc;",
        "    logic        err_addr;",
        "",
        "    assign spi_status = {4'h0, err_addr, err_crc, err_timeout, err_frame};",
        "",
        "    asic_cfg_reg_if u_asic_cfg_reg_if (.clk(sys_clk), .rst_n(rst_n));",
        "",
        "    spi_capture u_spi_capture (",
        "        .sys_clk(sys_clk), .rst_n(rst_n), .spi_csn_i(spi_csn_i),",
        "        .spi_sclk_i(spi_sclk_i), .spi_mosi_i(spi_mosi_i),",
        "        .miso_frame_i(miso_frame), .spi_miso_o(spi_miso_o),",
        "        .frame_done_o(frame_done), .frame_data_o(frame_data),",
        "        .sclk_count_o(sclk_count), .timeout_o(spi_timeout)",
        "    );",
        "",
        "    spi_core u_spi_core (",
        "        .sys_clk(sys_clk), .rst_n(rst_n), .frame_done_i(frame_done),",
        "        .frame_data_i(frame_data), .sclk_count_i(sclk_count),",
        "        .timeout_i(spi_timeout), .status_i(spi_status),",
        "        .reg_bus(u_asic_cfg_reg_if.master), .miso_frame_o(miso_frame),",
        "        .err_frame_o(err_frame), .err_timeout_o(err_timeout),",
        "        .err_crc_o(err_crc), .err_addr_o(err_addr)",
        "    );",
        "",
        "    reg_top u_reg_top (",
        "        .sys_clk(sys_clk),",
        "        .rst_n(rst_n),",
        "        .reg_bus(u_asic_cfg_reg_if.slave)" + ("," if user_ports else ""),
    ]
    for idx, field_item in enumerate(user_ports):
        comma = "," if idx != len(user_ports) - 1 else ""
        lines.append(f"        .{field_item.name}_o({field_item.name}_o){comma}")
    lines += ["    );", "endmodule", ""]
    return "\n".join(lines)


def generate_system_tb() -> str:
    return header("dig_top_system_tb.sv", "Generated SPI system smoke test", "Self-contained Verilator testbench for default and RW register access.").rstrip() + """
module dig_top_system_tb;
    import spi_frame_pkg::*;

    logic sys_clk;
    logic rst_n;
    logic spi_csn;
    logic spi_sclk;
    logic spi_mosi;
    logic spi_miso;
    logic [1:0] csa_clk_sel;
    logic [1:0] sadc_clk_sel;
    logic [1:0] dadc_clk_sel;
    logic [7:0] rd_data;

    initial begin
        $timeformat(-9, 2, " ns", 12);
        sys_clk = 1'b0;
        forever #17.86ns sys_clk = ~sys_clk;
    end

    spi_frame_bfm u_spi_frame (
        .spi_csn_o (spi_csn),
        .spi_sclk_o(spi_sclk),
        .spi_mosi_o(spi_mosi),
        .spi_miso_i(spi_miso)
    );

    dig_top u_dut (
        .sys_clk(sys_clk),
        .rst_n(rst_n),
        .spi_csn_i(spi_csn),
        .spi_sclk_i(spi_sclk),
        .spi_mosi_i(spi_mosi),
        .spi_miso_o(spi_miso),
        .csa_clk_sel_o(csa_clk_sel),
        .sadc_clk_sel_o(sadc_clk_sel),
        .dadc_clk_sel_o(dadc_clk_sel)
    );

    initial begin
        $dumpfile("sim/results/dig_top_system_tb.vcd");
        $dumpvars(0, dig_top_system_tb);
        rst_n = 1'b0;
        #300ns;
        rst_n = 1'b1;
        #500ns;

        u_spi_frame.read_reg(8'h68, rd_data);
        if (rd_data !== 8'h38) begin
            $fatal(1, "[DEFAULT_FAIL] addr=0x68 exp=0x38 got=0x%02h", rd_data);
        end

        u_spi_frame.read_reg(8'h6F, rd_data);
        if (rd_data !== 8'h00) begin
            $fatal(1, "[CHIP_BANK_FAIL] addr=0x6f exp=0x00 got=0x%02h", rd_data);
        end

        u_spi_frame.write_read_check(8'h6F, 8'h5A);
        u_spi_frame.write_read_check(8'h70, 8'h92);
        u_spi_frame.write_read_check(8'h90, 8'h15);
        u_spi_frame.read_reg(8'h90, rd_data);
        if (csa_clk_sel !== rd_data[1:0]) begin
            $fatal(1, "[PORT_FAIL] csa_clk_sel exp=0x%0h got=0x%0h", rd_data[1:0], csa_clk_sel);
        end

        $display("[%0t] [PASS] generated SPI register system smoke", $time);
        #200ns;
        $finish;
    end
endmodule
"""


def generate_cocotb_makefile() -> str:
    return """SIM ?= verilator
TOPLEVEL_LANG ?= verilog
TOPLEVEL ?= dig_top
COCOTB_TEST_MODULES ?= test_dig_top_module

PROJECT_ROOT := $(abspath ../..)
VERILOG_SOURCES := \\
  $(PROJECT_ROOT)/rtl/common/asic_cfg_reg_if.sv \\
  $(PROJECT_ROOT)/rtl/common/spi_frame_pkg.sv \\
  $(PROJECT_ROOT)/rtl/spi/spi_capture.sv \\
  $(PROJECT_ROOT)/rtl/spi/spi_core.sv \\
  $(PROJECT_ROOT)/rtl/reg/reg_79803_bank.sv \\
  $(PROJECT_ROOT)/rtl/reg/reg_user_bank.sv \\
  $(PROJECT_ROOT)/rtl/reg/reg_top.sv \\
  $(PROJECT_ROOT)/rtl/top/dig_top.sv

COMPILE_ARGS += -sv --timing --no-sched-zero-delay -Wno-fatal
COCOTB_HDL_TIMEUNIT ?= 1ns
COCOTB_HDL_TIMEPRECISION ?= 10ps
WAVES ?= 1

include $(shell cocotb-config --makefiles)/Makefile.sim
"""


def generate_cocotb_test() -> str:
    return """import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

SPI_HALF_PERIOD_NS = 50


def crc3(payload: int) -> int:
    crc = 0b111
    for bit_idx in range(20, -1, -1):
        bit = (payload >> bit_idx) & 1
        top = (crc >> 2) & 1
        crc = ((crc & 0b011) << 1) | bit
        if top:
            crc ^= 0b011
    return crc & 0b111


def frame_pack(rw: int, addr: int, data: int) -> int:
    payload = ((rw & 1) << 20) | ((addr & 0x7F) << 13) | ((data & 0xFF) << 5)
    payload |= ((addr >> 7) & 1) << 4
    return (payload << 3) | crc3(payload)


def frame_data(frame: int) -> int:
    return (frame >> 8) & 0xFF


async def spi_transfer(dut, tx_frame: int) -> int:
    rx_frame = 0
    dut.spi_csn_i.value = 0
    await Timer(500, unit=\"ns\")
    for bit_idx in range(23, -1, -1):
        dut.spi_mosi_i.value = (tx_frame >> bit_idx) & 1
        await Timer(SPI_HALF_PERIOD_NS, unit=\"ns\")
        dut.spi_sclk_i.value = 1
        await Timer(SPI_HALF_PERIOD_NS, unit=\"ns\")
        rx_frame |= int(dut.spi_miso_o.value) << bit_idx
        dut.spi_sclk_i.value = 0
    await Timer(500, unit=\"ns\")
    dut.spi_csn_i.value = 1
    dut.spi_mosi_i.value = 0
    await Timer(1000, unit=\"ns\")
    return rx_frame


async def spi_write(dut, addr: int, data: int):
    await spi_transfer(dut, frame_pack(0, addr, data))


async def spi_read(dut, addr: int) -> int:
    await spi_transfer(dut, frame_pack(1, addr, 0))
    rx_frame = await spi_transfer(dut, frame_pack(1, addr, 0))
    return frame_data(rx_frame)


@cocotb.test()
async def register_write_read_smoke(dut):
    cocotb.start_soon(Clock(dut.sys_clk, 35.72, unit=\"ns\").start())
    dut.rst_n.value = 0
    dut.spi_csn_i.value = 1
    dut.spi_sclk_i.value = 0
    dut.spi_mosi_i.value = 0
    for _ in range(10):
        await RisingEdge(dut.sys_clk)
    dut.rst_n.value = 1
    for _ in range(10):
        await RisingEdge(dut.sys_clk)

    assert await spi_read(dut, 0x68) == 0x38
    assert await spi_read(dut, 0x6F) == 0x00
    await spi_write(dut, 0x6F, 0x5A)
    assert await spi_read(dut, 0x6F) == 0x5A
    await spi_write(dut, 0x70, 0x92)
    assert await spi_read(dut, 0x70) == 0x92
    await spi_write(dut, 0x90, 0x15)
    assert await spi_read(dut, 0x90) == 0x15
    assert int(dut.csa_clk_sel_o.value) == 0x1
"""


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="ascii")


def generate_makefile(src: Path) -> str:
    text = src.read_text(encoding="ascii")
    text = text.replace(
        "cd $(PROJECT_ROOT)/sim/cocotb && $(MAKE) -f Makefile.cocotb",
        "cd $(PROJECT_ROOT)/sim/cocotb && conda run -n $(CONDA_ENV) $(MAKE) -f Makefile.cocotb",
    )
    return text


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="auto")
    parser.add_argument("--user-xlsx", default="JWQ79803_registers_user.xlsx")
    parser.add_argument("--chip-xlsx", default="JWQ79803_registers_79803.xlsx")
    args = parser.parse_args()

    root = Path(args.root)
    src_root = Path(".")
    user_regs = read_model(Path(args.user_xlsx))
    chip_regs = read_model(Path(args.chip_xlsx))
    copy_existing(src_root, root)
    write_text(root / "rtl/reg/reg_user_bank.sv", generate_bank("reg_user_bank", "reg_user_bank.sv", user_regs))
    write_text(root / "rtl/reg/reg_79803_bank.sv", generate_bank("reg_79803_bank", "reg_79803_bank.sv", chip_regs))
    write_text(root / "rtl/reg/reg_top.sv", generate_reg_top(user_regs, chip_regs))
    write_text(root / "rtl/top/dig_top.sv", generate_dig_top(user_regs))
    write_text(root / "sim/sv/pkg/reg_user_cfg_pkg.sv", generate_pkg("reg_user_cfg_pkg", "reg_user_cfg", user_regs))
    write_text(root / "sim/sv/pkg/reg_79803_cfg_pkg.sv", generate_pkg("reg_79803_cfg_pkg", "reg_79803_cfg", chip_regs))
    write_text(root / "sim/sv/dig_top_system_tb.sv", generate_system_tb())
    write_text(root / "sim/cocotb/Makefile.cocotb", generate_cocotb_makefile())
    write_text(root / "sim/cocotb/test_dig_top_module.py", generate_cocotb_test())
    for name in ["pattern_reg_79803_default.sv", "pattern_reg_user_default.sv", "pattern_reg_79803_rw.sv", "pattern_reg_user_rw.sv"]:
        write_text(root / "sim/sv/patterns" / name, "// Generated placeholder; use package classes for directed system patterns.\n")
    write_text(root / "sim/rtl_filelist.f", "\n".join([
        "rtl/common/asic_cfg_reg_if.sv",
        "rtl/common/spi_frame_pkg.sv",
        "rtl/spi/spi_capture.sv",
        "rtl/spi/spi_core.sv",
        "rtl/reg/reg_79803_bank.sv",
        "rtl/reg/reg_user_bank.sv",
        "rtl/reg/reg_top.sv",
        "rtl/top/dig_top.sv",
        "",
    ]))
    write_text(root / "sim/sv_system_filelist.f", "\n".join([
        "rtl/common/asic_cfg_reg_if.sv",
        "rtl/common/spi_frame_pkg.sv",
        "rtl/spi/spi_capture.sv",
        "rtl/spi/spi_core.sv",
        "rtl/reg/reg_79803_bank.sv",
        "rtl/reg/reg_user_bank.sv",
        "rtl/reg/reg_top.sv",
        "rtl/top/dig_top.sv",
        "sim/sv/pkg/reg_79803_cfg_pkg.sv",
        "sim/sv/pkg/reg_user_cfg_pkg.sv",
        "sim/sv/vip/spi_master_phy.sv",
        "sim/sv/vip/spi_frame_bfm.sv",
        "sim/sv/dig_top_system_tb.sv",
        "",
    ]))
    write_text(root / "sim/Makefile", generate_makefile(Path("sim/Makefile")))
    print(f"generated {root}: {len(chip_regs)} 79803 regs, {len(user_regs)} user regs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
