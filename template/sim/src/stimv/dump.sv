string wave_path;
initial begin
    if (!$value$plusargs("wave=%s", wave_path)) wave_path = "wave.vcd";
    $dumpfile(wave_path);
    $dumpvars(0, project_tb);
end
