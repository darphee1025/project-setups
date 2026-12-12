#!/usr/bin/env python3
"""Emit an eight-bit register bank for the project ILB v1.3 interface."""

import re

from register_definitions import (
    is_reserved_field, rc_list, rmw_list, ro_list, rwc_list,
    w1c_list, wo_list, wr_list,
)


def sv_reset(field):
    value = str(field["Reset Value"]).strip()
    if value.lower().startswith("0x"):
        return f"{field['Size']}'h{value[2:]}"
    if "'" in value:
        return value
    return f"{field['Size']}'d{int(value)}"


DFT_PASSWORD_FIELDS = {"scan_fast_out", "pll_bypass_out", "scan_mode_out", "iddq_en_out"}
FACTORY_PROTECTED_FIELDS = {"scan_mode_out", "iddq_en_out"}


def field_ports(field, dft_user_bank=False):
    if is_reserved_field(field):
        return []
    name = field["Bit field"].lower()
    access = field["Host Access Type"].upper()
    width = field["Field Range"]
    if access in ro_list | rc_list:
        return [f"input  logic {width} {name}"]
    if access not in wr_list | rmw_list | rwc_list | wo_list | w1c_list:
        raise ValueError(f"{name}: unsupported access type {access}")
    ports = []
    if field.get("Ports Output") or (dft_user_bank and name in DFT_PASSWORD_FIELDS):
        ports.append(f"output logic {width} {name}")
    if access in rwc_list:
        ports.append(f"input  logic {width} {name}_clr")
    elif access in w1c_list:
        ports.append(f"input  logic {width} {name}_set")
    return ports


def emit_field(register, field, dft_user_bank=False):
    name = field["Bit field"].lower()
    access = field["Host Access Type"].upper()
    bits = field["Bit Range"]
    reset = sv_reset(field)
    if is_reserved_field(field):
        print(f"// {register} {bits} reserved, reset {reset}")
        return
    description = field["Description"].replace("*/", "* /")
    print(f"/* type: {access}; addr: {field['Address']}; bitposition: {field['Bit Position']}; size: {field['Size']}")
    for line in description.splitlines():
        if not re.search(r"[\u3400-\u9fff\uf900-\ufaff]", line):
            print(line)
    print("*/")
    if access in ro_list:
        print(f"wire {field['Field Range']} {name}_ro = {name};")
        return
    storage = f"{name}_rc" if access in rc_list else name
    address = int(field["Address"], 16)
    print(f"always_ff @(posedge clk_i or negedge rst_n_i) begin : H{address:02X}_{register.upper()}X{name.upper()}")
    print("    if (!rst_n_i)")
    print(f"        {storage} <= #UDLY {reset};")
    write = f"{register}_wr"
    data = f"wr_data{bits}"
    if access in rc_list:
        print(f"    else if ({register}_rd)")
        print(f"        {storage} <= #UDLY {name};")
        print("    else")
        print(f"        {storage} <= #UDLY {storage} | {name};")
    elif access in w1c_list:
        print(f"    else if ({write})")
        print(f"        {storage} <= #UDLY ({storage} & ~{data}) | {name}_set;")
        print("    else")
        print(f"        {storage} <= #UDLY {storage} | {name}_set;")
    else:
        if access in rmw_list and not dft_user_bank:
            write += " && conf_m"
        if dft_user_bank and name in FACTORY_PROTECTED_FIELDS:
            write += " && factory_write_en_i"
        print(f"    else if ({write})")
        print(f"        {storage} <= #UDLY {data};")
        if access in rwc_list:
            print(f"    else if (|{name}_clr)")
            print(f"        {storage} <= #UDLY '0;")
        elif access in wo_list:
            print("    else")
            print(f"        {storage} <= #UDLY '0;")
    print("end\n")


def gen_rtl_block(args, reglist, regmap):
    print("/*=====================================================================")
    print("Project    : JWQ79803")
    print(f"File       : {args.name}.sv")
    print("Function   : Generated ILB register bank")
    print("Description: Register storage, field decode and zero-wait access.")
    print("=======================================================================*/")
    print("`timescale 1ns/10ps\n")
    print(f"module {args.name} #(")
    print("    parameter UDLY = 1")
    print(")(")
    fields = [field for name, _ in reglist for field in regmap[name]]
    dft_user_bank = args.name == "ilb_reg_bank_user"
    ports = []
    for field in fields:
        for port in field_ports(field, dft_user_bank):
            ports.append((port, field["Address"], field["Host Access Type"], sv_reset(field)))
    if dft_user_bank:
        ports.append(("input  logic factory_write_en_i", "", "", "factory write permission"))
    has_rmw = any(f["Host Access Type"].upper() in rmw_list
                  for f in fields if not is_reserved_field(f))
    has_conf_m = any(f["Bit field"].lower() == "conf_m" for f in fields)
    if has_rmw and not has_conf_m and not dft_user_bank:
        ports.append(("input  logic conf_m", "", "", "RMW write enable"))
    port_parts = []
    for port, address, access, reset in ports:
        parts = port.split()
        direction, kind = parts[:2]
        width, name = (parts[2], parts[3]) if len(parts) == 4 else ("", parts[2])
        port_parts.append((direction, kind, width, name, address, access, reset))
    name_width = max([len(item[3]) for item in port_parts] + [len("rst_n_i"), len("reg_bus")])
    address_width = max([len(str(item[4])) for item in port_parts] + [4])
    access_width = max([len(str(item[5])) for item in port_parts] + [1])
    for direction, kind, width, name, address, access, reset in port_parts:
        if address:
            comment = f"{address:<{address_width}} : {access:<{access_width}} : {reset}"
        else:
            comment = reset
        print(f"    {direction:<6} {kind:<16} {width:<6} {name:<{name_width}}, // {comment}")
    print(f"    {'input':<6} {'logic':<16} {'':<6} {'clk_i':<{name_width}},")
    print(f"    {'input':<6} {'logic':<16} {'':<6} {'rst_n_i':<{name_width}},")
    print(f"    {'':<6} {'reg_bus_if.slave':<16} {'':<6} reg_bus")
    print(");\n")

    print("// Internal field declarations")
    for field in fields:
        access = field["Host Access Type"].upper()
        if is_reserved_field(field) or access in ro_list:
            continue
        name = field["Bit field"].lower()
        if access in rc_list:
            print(f"logic {field['Field Range']:<10} {name}_rc;")
        elif not field.get("Ports Output") and not (dft_user_bank and name in DFT_PASSWORD_FIELDS):
            print(f"logic {field['Field Range']:<10} {name};")
    print("\n// ILB request decode")
    print("logic       addr_hit;")
    print("logic [7:0] read_data;")
    print("")
    print("wire [7:0]  wr_addr = reg_bus.reg_addr;")
    print("wire [7:0]  rd_addr = reg_bus.reg_addr;")
    print("wire [7:0]  wr_data = reg_bus.reg_wdata;")
    print("wire        wr_en   = reg_bus.reg_ready && !reg_bus.reg_error && reg_bus.reg_write;")
    print("wire        rd_en   = reg_bus.reg_ready && !reg_bus.reg_error && !reg_bus.reg_write;")
    print("")
    print("assign reg_bus.reg_ready = reg_bus.reg_req   && reg_bus.reg_sel;")
    print("assign reg_bus.reg_error = reg_bus.reg_ready && !addr_hit;")

    register_width = max(len(name) for name, _ in reglist) + 4
    address_width = max(len("ADDR_" + name.upper()) for name, _ in reglist)
    print("\n// Register addresses")
    for name, attrs in reglist:
        address_name = "ADDR_" + name.upper()
        print(f"localparam logic [7:0] {address_name:<{address_width}} = 8'h{int(attrs['Address'], 16):02x};")
    print("\n// Register declarations")
    for name, attrs in reglist:
        print(f"wire [7:0] {name.lower() + '_reg':<{register_width}}; // {attrs['Address']}")
    print("\n// Register write/read enable logic")
    for name, attrs in reglist:
        register = name.lower()
        address = "ADDR_" + name.upper()
        active = {f["Host Access Type"].upper()
                  for f in regmap[name] if not is_reserved_field(f)}
        if active & (wr_list | rmw_list | rwc_list | wo_list | w1c_list):
            print(f"wire {register + '_wr':<{register_width}} = (wr_addr == {address:<{address_width}}) && wr_en;")
        if active & rc_list:
            print(f"wire {register + '_rd':<{register_width}} = (rd_addr == {address:<{address_width}}) && rd_en;")

    for name, attrs in reglist:
        register = name.lower()
        print(f"\n////////////// {name} register block ({attrs['Address']}) ///////////////")
        for field in regmap[name]:
            emit_field(register, field, dft_user_bank)

    target_width = max(len(name) + len(field["Bit Range"]) + 4
                       for name, _ in reglist for field in regmap[name])
    value_width = max([len(field["Bit field"]) + 3 for field in fields] +
                      [len(sv_reset(field)) for field in fields])
    print("\n// Register bit assign logic")
    for name, attrs in reglist:
        register = name.lower()
        used_bits = set()
        for field in regmap[name]:
            lsb = field["Bit Position"]
            used_bits.update(range(lsb, lsb + field["Size"]))
            field_name = field["Bit field"].lower()
            access = field["Host Access Type"].upper()
            if is_reserved_field(field):
                value = sv_reset(field)
            elif access in ro_list:
                value = field_name + "_ro"
            elif access in rc_list:
                value = field_name + "_rc"
            elif access in wo_list:
                value = "'0"
            else:
                value = field_name
            target = register + "_reg" + field["Bit Range"]
            print(f"assign {target:<{target_width}} = {value:<{value_width}}; // {attrs['Address']}")
        for bit in sorted(set(range(8)) - used_bits):
            target = f"{register}_reg[{bit}]"
            print(f"assign {target:<{target_width}} = {"1'b0":<{value_width}}; // {attrs['Address']} unmapped")

    print("\n// Address hit and read mux")
    print("always_comb begin")
    print("    addr_hit = 1'b1;")
    print("    case (rd_addr)")
    for name, attrs in reglist:
        print(f"        {'ADDR_' + name.upper():<{address_width}} : read_data = {name.lower()}_reg;")
    print("        default: begin")
    print("            addr_hit  = 1'b0;")
    print("            read_data = '0;")
    print("        end")
    print("    endcase")
    print("end\n")
    print("// Registered ILB read response")
    print("always_ff @(posedge clk_i or negedge rst_n_i) begin : BLOCK_READ")
    print("    if (!rst_n_i)")
    print("        reg_bus.reg_rdata <= '0;")
    print("    else if (rd_en)")
    print("        reg_bus.reg_rdata <= read_data;")
    print("end")
    print(f"endmodule : {args.name}")
