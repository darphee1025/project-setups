# Add project-specific simulator flags after cocotb has installed its mandatory
# VPI/debug flags.  Keeping these separate avoids command-line variables
# overriding cocotb's COMPILE_ARGS and SIM_ARGS additions.
ifndef COCOTB_MAKEFILE
$(error COCOTB_MAKEFILE must point to cocotb Makefile.sim)
endif

include $(COCOTB_MAKEFILE)

override COMPILE_ARGS += $(PROJECT_COMPILE_ARGS)
override SIM_ARGS += $(PROJECT_SIM_ARGS)

