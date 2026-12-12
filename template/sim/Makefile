.DEFAULT_GOAL := help
SIM ?= verilator
.PHONY: help test-module test-chip test-fpga test-pyuvm
help:
	@echo 'Simulation starter: make -C sim <target> [SIM=verilator|vcs]'
	@printf '  %-38s %s\n' 'make -C sim help' 'show this command list' 'make -C sim test-module' 'module example only' 'make -C sim test-chip' 'chip example only' 'make -C sim test-fpga' 'FPGA-scope example only; no real wrapper' 'make -C sim test-pyuvm' 'pyuvm example only'
	@echo 'Traditional SV: source setup.sh; gogo smoke_case -vl (or -vcs)'
	@echo 'Per-scope wave/cov/lint/clean: make -C sim/cocotb/<scope> help'
	@echo 'Outputs: sim/results/; traditional logs: sim/logs/ and sim/waves/'
test-module:
	$(MAKE) -C cocotb/module/dig_top test SIM=$(SIM)
test-chip:
	$(MAKE) -C cocotb/chip test SIM=$(SIM)
test-fpga:
	$(MAKE) -C cocotb/fpga test SIM=$(SIM)
test-pyuvm:
	$(MAKE) -C pyuvm test SIM=$(SIM)
