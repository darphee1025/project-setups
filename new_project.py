#!/usr/bin/env python3
"""Create a standalone RTL starter without changing an existing directory."""
import argparse
import re
import shutil
import sys
from pathlib import Path

parser=argparse.ArgumentParser(description='Create an RTL project with SV pattern, cocotb and pyuvm starters.')
parser.add_argument('name', help='project name: letters, digits, underscore or hyphen')
parser.add_argument('destination', nargs='?', help='new project directory (default: ./<name>)')
args=parser.parse_args()
if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', args.name):
    parser.error('name must begin with a letter and contain only letters, digits, underscore or hyphen')
target=Path(args.destination or args.name).expanduser().absolute()
if any(c.isspace() for c in str(target)):
    parser.error('destination cannot contain whitespace: simulation Makefile source paths do not support it')
if target.exists() or target.is_symlink():
    parser.error(f'destination already exists; refusing to overwrite: {target}')
template=Path(__file__).resolve().parent/'template'
if not (template/'sim'/'Makefile').is_file():
    parser.error(f'template not found: {template}')
try:
    shutil.copytree(template, target)
    for rel in ('README.md','project.mk'):
        p=target/rel
        p.write_text(p.read_text().replace('__PROJECT_NAME__',args.name))
    # The starter uses a consistent mode for all created files and directories.
    for path in (target, *target.rglob('*')):
        if not path.is_symlink():
            path.chmod(0o755)
except OSError as exc:
    print(f'Project generation failed: {exc}; inspect {target} before retrying',file=sys.stderr)
    sys.exit(1)
print(f'Created: {target}')
print('Next: cd into the directory, source setup.sh, then run make help')
