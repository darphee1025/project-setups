"""Generate field-level SystemVerilog tasks backed by the ILB reference BFM."""

from gen_reg_cfg_sv import parse_reset_value
from register_definitions import (
    is_reserved_field, rc_list, rmw_list, ro_list, rwc_list, w0c_list, w1c_list, wc_list,
    wo_list, wr_list,
)


def field_tasks(regmap):
    """Yield the same address-qualified field task names to both generators."""
    for register, fields in regmap.items():
        for field in fields:
            name = field['Bit field'].lower()
            if is_reserved_field(field):
                continue
            address = int(field['Address'], 16)
            yield f'H{address:02X}_{register.lower()}_{name}', field, fields


def field_mask(field):
    return ((1 << field['Size']) - 1) << field['Bit Position']


def access(field):
    return field['Host Access Type'].strip().upper()


def write_context(target, fields):
    """Identify companion storage and unsafe reads on the same byte."""
    preserve = 0
    idle_ones = 0
    needs_explicit_data = False
    for field in fields:
        if field is target:
            continue
        if is_reserved_field(field):
            reset = parse_reset_value(field['Reset Value'], field['Size'])
            idle_ones |= (reset << field['Bit Position']) & field_mask(field)
            continue
        kind = access(field)
        if kind in wr_list | rmw_list | rwc_list:
            preserve |= field_mask(field)
        if kind in w0c_list:
            idle_ones |= field_mask(field)
        if kind in rc_list | rwc_list:
            needs_explicit_data = True
    return preserve, idle_ones, bool(preserve and needs_explicit_data)


def gen_task_block(args, reglist, regmap):
    print(f"""// Verification only. Instantiate one master per ILB bus.
// Requires reg_bus_pkg, reg_bus_if, ilb_bfm_pkg, and ilb_task_bfm.
// RO/RC helpers check the first read. Reading an RC byte consumes its status.
// For mixed side-effect bytes, other_wdata supplies the writable sibling bits.
`timescale 1ns/10ps
module {args.name}_task (
    input logic clk_i,
    input logic rst_n_i,
    reg_bus_if.master bus
);
    import reg_bus_pkg::*;
    import ilb_bfm_pkg::*;

    ilb_task_bfm u_bfm (.clk_i(clk_i), .rst_ni(rst_n_i), .bus(bus));

    task automatic ilb_read(input reg_addr_t address, output reg_data_t data);
        ilb_bfm_status_t status;
        u_bfm.ilb_read(address, data, status);
        if (status != ILB_BFM_OK)
            $fatal(1, "%m ILB read failed addr=%h status=%0d", address, status);
    endtask

    task automatic ilb_write(input reg_addr_t address, input reg_data_t data);
        ilb_bfm_status_t status;
        u_bfm.ilb_write(address, data, status);
        if (status != ILB_BFM_OK)
            $fatal(1, "%m ILB write failed addr=%h status=%0d", address, status);
    endtask
""")
    for name, field, siblings in field_tasks(regmap):
        kind = access(field)
        is_write = kind in wr_list | rmw_list | rwc_list | w1c_list | w0c_list | wc_list | wo_list
        if not is_write and kind not in ro_list | rc_list:
            raise ValueError(f"Unsupported host access {kind} for {name}")

        addr = f"8'h{int(field['Address'], 16):02X}"
        preserve, idle_ones, explicit = write_context(field, siblings)
        size = field['Size']
        lsb = field['Bit Position']
        bits = f"[{lsb}]" if size == 1 else f"[{lsb + size - 1}:{lsb}]"
        width = "" if size == 1 else f" [{size - 1}:0]"
        inputs = f"input logic{width} data"
        if is_write and explicit:
            inputs += ", input reg_data_t other_wdata"
        print(f"    task automatic {name}_task({inputs});")
        print("        reg_data_t value;")
        if is_write:
            if preserve:
                if explicit:
                    print(f"        value = other_wdata & 8'h{preserve:02X};")
                else:
                    print(f"        ilb_read({addr}, value);")
                    print(f"        value &= 8'h{preserve:02X};")
            else:
                print("        value = '0;")
            if idle_ones:
                print(f"        value |= 8'h{idle_ones:02X};")
            print(f"        value{bits} = data;")
            print(f"        ilb_write({addr}, value);")

        # Avoid destructive readback or treating a self-clearing bit as storage.
        has_read_side_effect = any(access(other) in rc_list and not is_reserved_field(other)
                                   for other in siblings)
        if not is_write or (kind in wr_list | rmw_list and not has_read_side_effect):
            print(f"        ilb_read({addr}, value);")
            print(f"        if (value{bits} !== data)")
            print(f'            $error("%m readback addr=%h expected=%h actual=%h", {addr}, data, value{bits});')
        print("    endtask\n")
    print("endmodule")
