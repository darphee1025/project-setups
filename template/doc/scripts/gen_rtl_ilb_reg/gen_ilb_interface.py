#!/usr/bin/env python
"""Generate the ILB v1.3 package and interface."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

PACKAGE_TEMPLATE = """/*=====================================================================
Project    : ILB
File       : reg_bus_pkg.sv
Author     : dfxiao
Date       : 2026-10-25
Function   : ILB register bus shared package
Description: REGBUS-SPEC-001 v1.3 Appendix A: address/data widths, shared
             types, and idle snapshot constants. The constants carry no
             transaction protocol semantics.
=======================================================================*/
`timescale 1ns/10ps

package reg_bus_pkg;

    parameter int unsigned REG_ADDR_WIDTH = {address_width};
    parameter int unsigned REG_DATA_WIDTH = {data_width};

    typedef logic [REG_ADDR_WIDTH-1:0] reg_addr_t;
    typedef logic [REG_DATA_WIDTH-1:0] reg_data_t;

    typedef struct packed {
        logic      reg_req  ;
        logic      reg_sel  ;
        logic      reg_write;
        reg_addr_t reg_addr ;
        reg_data_t reg_wdata;
    } reg_bus_req_t;

    typedef struct packed {
        reg_data_t reg_rdata;
        logic      reg_ready;
        logic      reg_error;
    } reg_bus_rsp_t;

    localparam reg_bus_req_t REG_BUS_REQ_IDLE = '{reg_req: 1'b0, reg_sel: 1'b0, reg_write: 1'b0, reg_addr: '0, reg_wdata: '0};
    localparam reg_bus_rsp_t REG_BUS_RSP_IDLE = '{reg_rdata: '0, reg_ready: 1'b0, reg_error: 1'b0};

endpackage : reg_bus_pkg
"""
INTERFACE_TEMPLATE = """/*=====================================================================
Project    : ILB
File       : reg_bus_if.sv
Author     : dfxiao
Date       : 2026-10-25
Function   : ILB register bus interface
Description: REGBUS-SPEC-001 v1.3 Appendix B: request/response signals
             and master/slave/monitor modports. Directions are defined
             exclusively by the modport declarations.
=======================================================================*/
`timescale 1ns/10ps

interface reg_bus_if;

    import reg_bus_pkg::*;

    logic      reg_req;
    logic      reg_sel;
    logic      reg_write;
    reg_addr_t reg_addr;
    reg_data_t reg_wdata;
    reg_data_t reg_rdata;
    logic      reg_ready;
    logic      reg_error;

    modport master( output reg_req, output reg_sel, output reg_write, output reg_addr, output reg_wdata, input  reg_rdata, input  reg_ready, input  reg_error);
    modport slave(  input  reg_req, input  reg_sel, input  reg_write, input  reg_addr, input  reg_wdata, output reg_rdata, output reg_ready, output reg_error);
    modport monitor(input  reg_req, input  reg_sel, input  reg_write, input  reg_addr, input  reg_wdata, input  reg_rdata, input  reg_ready, input  reg_error);

endinterface : reg_bus_if
"""


def generate(output_dir, address_width=8, data_width=8):
    if address_width <= 0 or data_width <= 0:
        raise ValueError("ILB address and data widths must be positive")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    package = (PACKAGE_TEMPLATE.replace("{address_width}", str(address_width))
               .replace("{data_width}", str(data_width)))
    for filename, content in (("reg_bus_pkg.sv", package),
                              ("reg_bus_if.sv", INTERFACE_TEMPLATE)):
        with TemporaryDirectory(dir=output_dir) as staging:
            artifact = Path(staging) / filename
            artifact.write_text(content, encoding="utf-8")
            artifact.chmod(0o755)
            artifact.replace(output_dir / filename)


def main():
    parser = argparse.ArgumentParser(description="Generate ILB package and interface")
    parser.add_argument("--addr-width", type=int, default=8)
    parser.add_argument("--data-width", type=int, default=8)
    parser.add_argument("-o", "--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        generate(args.output_dir, args.addr_width, args.data_width)
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
