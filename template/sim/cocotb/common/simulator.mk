# Shared cocotb simulator policy for chip- and module-level regressions.
SIM ?= verilator
WAVES ?= 0
SIM_BUILD ?= sim_build_$(SIM)
SIM_DEFINES ?=

ifeq ($(SIM),verilator)
PROJECT_COMPILE_ARGS += --timing $(addprefix -D,$(SIM_DEFINES))
ifeq ($(WAVES),1)
PROJECT_COMPILE_ARGS += --trace --trace-structs
PROJECT_SIM_ARGS += --trace
WAVE_FILE := dump.vcd
endif
else ifeq ($(SIM),vcs)
PROJECT_COMPILE_ARGS += $(addprefix +define+,$(SIM_DEFINES))
ifeq ($(WAVES),1)
VERDI_HOME ?= $(NOVAS_HOME)
ifeq ($(strip $(VERDI_HOME)),)
$(error VERDI_HOME or NOVAS_HOME must be set for SIM=vcs WAVES=1)
endif
FSDB_PLI_DIR ?= $(VERDI_HOME)/share/PLI/VCS/LINUX64
PROJECT_COMPILE_ARGS += +define+FSDB_DUMP +define+FSDB_TOP=$(TOPLEVEL)
PROJECT_COMPILE_ARGS += -P $(FSDB_PLI_DIR)/novas.tab $(FSDB_PLI_DIR)/pli.a
VERILOG_SOURCES += $(PROJECT_ROOT)/sim/cocotb/common/fsdb_dump.sv
WAVE_FILE := dump.fsdb
endif

else
$(error Unsupported SIM=$(SIM); supported simulators are verilator and vcs)
endif

COCOTB_RUNNER := $(PROJECT_ROOT)/sim/cocotb/common/cocotb_runner.mk
