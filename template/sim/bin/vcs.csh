#!/usr/bin/env bash
exec "$(dirname "$0")/gogo" "${1:-smoke_case}" -vcs
