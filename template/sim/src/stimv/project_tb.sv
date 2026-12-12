`timescale 1ns/10ps
module project_tb;
    logic din;
    wire dout;
    dig_top u_dut (
        .din_i  ( din  ),
        .dout_o ( dout )
    );
    `include "dump.sv"
    `include "ptn.sv"
endmodule
