.DEFAULT_GOAL := help
.PHONY: help test-module test-chip test-fpga test-pyuvm
help:
	@$(MAKE) --no-print-directory -C sim help
test-module test-chip test-fpga test-pyuvm:
	@$(MAKE) -C sim $@ SIM=$(or $(SIM),verilator)
