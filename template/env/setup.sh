#!/usr/bin/env bash
# Source via project-root setup.sh or directly, in bash or zsh.
if [[ -n ${ZSH_VERSION:-} ]]; then _setup_source=${(%):-%N}; else _setup_source=${BASH_SOURCE[0]}; fi
export PROJECT="$(cd "$(dirname "$_setup_source")/.." && pwd)"
export PATH="$PROJECT/sim/bin:$PATH"
alias cdtop='cd "$PROJECT"'
alias cdhdl='cd "$PROJECT/hdl"'
alias cdsim='cd "$PROJECT/sim"'
alias cddoc='cd "$PROJECT/doc"'
alias cdcocotb='cd "$PROJECT/sim/cocotb"'
alias cdchip='cd "$PROJECT/sim/cocotb/chip"'
alias cdmodule='cd "$PROJECT/sim/cocotb/module"'
alias cdfpga='cd "$PROJECT/sim/cocotb/fpga"'
unset _setup_source
