initial begin
    din = 0;
    #10;
    if (dout !== 0) $fatal(1, "smoke: expected 0");
    din = 1;
    #10;
    if (dout !== 1) $fatal(1, "smoke: expected 1");
    $display("PASS: smoke_case placeholder passthrough");
    $finish;
end
