#!/usr/bin/env bash
set -euo pipefail
source_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
prefix="${HOME}/.local"
if [[ $# -gt 0 ]]; then
    if [[ $# -ne 2 || "$1" != "--prefix" || -z "$2" ]]; then
        echo "Usage: ./install.sh [--prefix <installation-prefix>]" >&2
        exit 2
    fi
    prefix="$2"
fi
install_dir="$prefix/share/rtl-project-template"
command_path="$prefix/bin/project-setups"
if [[ -e "$install_dir" || -L "$install_dir" || -e "$command_path" || -L "$command_path" ]]; then
    printf 'Installation stopped: %s or %s already exists. Back up or move the existing installation first.\n' "$install_dir" "$command_path" >&2
    exit 1
fi
mkdir -p "$(dirname "$install_dir")" "$(dirname "$command_path")"
mkdir "$install_dir"
cp -R "$source_dir/template" "$install_dir/template"
cp "$source_dir/new_project.py" "$install_dir/new_project.py"
chmod -R 755 "$install_dir"
ln -s "$install_dir/new_project.py" "$command_path"
printf 'Installed: %s\nCommand: %s\n' "$install_dir" "$command_path"
printf 'Ensure %s is on PATH, then run: project-setups <project_name>\n' "$(dirname "$command_path")"
