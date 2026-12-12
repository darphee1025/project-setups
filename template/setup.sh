#!/usr/bin/env bash
# Source this script from bash or zsh, from any working directory.
if [[ -n ${ZSH_VERSION:-} ]]; then _root_setup_source=${(%):-%N}; else _root_setup_source=${BASH_SOURCE[0]}; fi
source "$(cd "$(dirname "$_root_setup_source")" && pwd)/env/setup.sh"
unset _root_setup_source
