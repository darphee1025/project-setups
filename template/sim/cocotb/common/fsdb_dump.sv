`ifdef FSDB_DUMP
module cocotb_fsdb_dump;

    string fsdb_file;

    initial begin
        if (!$value$plusargs("fsdbfile=%s", fsdb_file)) begin
            fsdb_file = "dump.fsdb";
        end
        $fsdbDumpfile(fsdb_file);
        $fsdbDumpvars(0, `FSDB_TOP);
        $fsdbDumpMDA(0, `FSDB_TOP);
        $fsdbDumpSVA(0, `FSDB_TOP);
    end

endmodule

bind `FSDB_TOP cocotb_fsdb_dump u_cocotb_fsdb_dump();
`endif
