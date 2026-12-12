# FPGA integration

Put the project-specific FPGA wrapper in `rtl/`, pin mapping in
`syn/config/xdc/`, and supported Vivado scripts in `syn/vivado/`.
Configure the board, device, reset/clocking, electrical levels and pin mapping
for this project before use. No board, wrapper, device or bitstream flow is
preconfigured; `sim/cocotb/fpga/` initially tests only the placeholder DUT.
