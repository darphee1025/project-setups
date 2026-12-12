# Common single-case starter. Supply project RTL and adapt the case per project.
SHELL := /bin/bash
PYTHON ?= python3
SIM ?= verilator
CASE ?= test_smoke
SEED ?= 1
TOPLEVEL_LANG := verilog
TOPLEVEL ?= dig_top
TEST_NAME := $(CASE)
COCOTB_TEST_MODULES := cases.$(CASE)
COCOTB_HDL_TIMEUNIT ?= 1ns
COCOTB_HDL_TIMEPRECISION ?= 10ps
VERILOG_SOURCES ?= $(PROJECT_ROOT)/hdl/top/dig_top.sv
include $(PROJECT_ROOT)/sim/cocotb/common/simulator.mk
COCOTB_CONFIG ?= $(shell command -v cocotb-config 2>/dev/null)
COCOTB_MAKEFILE := $(if $(COCOTB_CONFIG),$(shell $(COCOTB_CONFIG) --makefiles)/Makefile.sim,)
RESULT_SCOPE ?= $(SCOPE)
WAVE_ROOT := $(PROJECT_ROOT)/sim/results/$(RESULT_SCOPE)/waves
ARCHIVE := $(WAVE_ROOT)/$(CASE)/$(SIM)
RAW_WAVE = $(if $(filter vcs,$(SIM)),dump.fsdb,dump.vcd)
export PROJECT_ROOT SCOPE RESULT_SCOPE
export COCOTB_RANDOM_SEED := $(SEED)
.PHONY: help check-rtl check-cases list-cases test test-case wave wave-case cov lint clean
help:
	@echo 'Usage: make <target> [SIM=verilator|vcs] [CASE=test_smoke] [SEED=1]'
	@printf '  %-45s %s\n' 'make help' 'show this help without cocotb installed' 'make list-cases' 'list available case modules' 'make test' 'run the selected case; results.xml' 'make test-case CASE=test_smoke' 'run one case' 'make wave' 'archive every case separately (VCD by default)' 'make wave-case CASE=test_smoke' 'archive one selected case' 'make wave SIM=vcs' 'archive FSDB; requires VCS and Verdi PLI' 'make cov' 'run selected case and write functional JSON/Markdown' 'make lint' 'Verilator lint example DUT' 'make clean' 'remove local builds and this scope wave archive'
	@echo 'Artifacts: sim/results/$(RESULT_SCOPE)/waves/<case>/<sim>/; coverage: sim/results/$(RESULT_SCOPE)/coverage.*'
	@echo 'Supply project RTL in hdl/top/dig_top.sv or set TOPLEVEL and VERILOG_SOURCES; adapt the example tests.'
ifneq ($(SCOPE),pyuvm)
	@printf '  %-45s %s\n' 'make check-cases' 'validate cocotb case entries without importing them'
endif

check-rtl:
	@test -n "$(strip $(VERILOG_SOURCES))" || { echo 'No RTL sources configured; set VERILOG_SOURCES and TOPLEVEL'; exit 2; }
	@for src in $(VERILOG_SOURCES); do test -f "$$src" || { echo "Missing RTL source: $$src; provide project RTL or set VERILOG_SOURCES and TOPLEVEL"; exit 2; }; done

test wave wave-case cov lint: check-rtl

# cocotb suites use the static AST contract; pyuvm classes use a different
# entry format and keep their existing filename discovery and run behavior.
ifneq ($(SCOPE),pyuvm)
CASE_DISCOVERY := $(PROJECT_ROOT)/sim/cocotb/common/discover_cases.py
check-cases:
	@$(PYTHON) "$(CASE_DISCOVERY)" --case-dir "$(CURDIR)/cases" --format validate
list-cases: check-cases
	@$(PYTHON) "$(CASE_DISCOVERY)" --case-dir "$(CURDIR)/cases" --format list
test wave wave-case cov: check-cases
else
list-cases:
	@find cases -maxdepth 1 -name 'test_*.py' -exec basename {} .py \; | sort
endif
test:
	@test -f cases/$(CASE).py || { echo 'Unknown CASE=$(CASE); see make list-cases'; exit 2; }
	@test -n "$(COCOTB_MAKEFILE)" || { echo 'cocotb-config unavailable; activate the project Python environment'; exit 1; }
	$(MAKE) -f $(COCOTB_RUNNER) COCOTB_MAKEFILE=$(COCOTB_MAKEFILE) SIM=$(SIM) SIM_BUILD=$(SIM_BUILD) TOPLEVEL=$(TOPLEVEL) TOPLEVEL_LANG=$(TOPLEVEL_LANG) COCOTB_TEST_MODULES=$(COCOTB_TEST_MODULES) VERILOG_SOURCES="$(VERILOG_SOURCES)" COCOTB_HDL_TIMEUNIT=$(COCOTB_HDL_TIMEUNIT) COCOTB_HDL_TIMEPRECISION=$(COCOTB_HDL_TIMEPRECISION) PROJECT_COMPILE_ARGS="$(PROJECT_COMPILE_ARGS)" PROJECT_SIM_ARGS="$(PROJECT_SIM_ARGS)"
test-case: test
wave:
	@set -e; for case_file in cases/test_*.py; do case_name=$$(basename "$$case_file" .py); $(MAKE) wave-case CASE=$$case_name SIM=$(SIM) SEED=$(SEED); done
wave-case:
	@test -f cases/$(CASE).py || { echo 'Unknown CASE=$(CASE)'; exit 2; }
	rm -rf "$(SIM_BUILD)"
	@mkdir -p "$(ARCHIVE)"
	@rm -f "$(RAW_WAVE)" results.xml .wave.log
	@set +e; set -o pipefail; $(MAKE) test WAVES=1 2>&1 | tee .wave.log; status=$${PIPESTATUS[0]}; \
	$(PYTHON) $(PROJECT_ROOT)/sim/cocotb/common/archive_wave_run.py --project-root "$(PROJECT_ROOT)" --scope "$(SCOPE)" --case "$(CASE)" --simulator "$(SIM)" --source-wave "$(RAW_WAVE)" --source-results results.xml --run-log .wave.log --output-dir "$(ARCHIVE)" --link-dir "$(CURDIR)" --command "make wave-case CASE=$(CASE) SIM=$(SIM) SEED=$(SEED)" --exit-code $$status --remove-source; archive_status=$$?; if [ $$status -ne 0 ]; then exit $$status; fi; exit $$archive_status
cov:
	@rm -f "$(PROJECT_ROOT)/sim/results/$(RESULT_SCOPE)/coverage.json" "$(PROJECT_ROOT)/sim/results/$(RESULT_SCOPE)/coverage.md"
	FUNCTIONAL_COVERAGE=1 $(MAKE) test
lint:
	verilator --lint-only --timing --top-module $(TOPLEVEL) $(VERILOG_SOURCES)
clean:
	rm -rf sim_build_verilator sim_build_vcs __pycache__ cases/__pycache__ results.xml dump.vcd dump.fsdb .wave.log latest latest-verilator latest-vcs "$(WAVE_ROOT)"
