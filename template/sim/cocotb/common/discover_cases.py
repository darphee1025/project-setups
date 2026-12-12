#!/usr/bin/env python3
"""Statically discover runnable cocotb case modules.

The scanner never imports a test module, so listing cases cannot start cocotb,
touch DUT state, or depend on simulator libraries.
"""

import argparse
import ast
import fnmatch
from pathlib import Path
import sys


def is_cocotb_test(decorator):
    """Recognize @cocotb.test and @cocotb.test(...)."""
    node = decorator.func if isinstance(decorator, ast.Call) else decorator
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "test"
        and isinstance(node.value, ast.Name)
        and node.value.id == "cocotb"
    )


def registered_group(node):
    """Return the literal group from register_group(globals(), "group")."""
    if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
        return None
    call = node.value
    if not isinstance(call.func, ast.Name) or call.func.id != "register_group":
        return None
    if len(call.args) != 2 or call.keywords:
        return None
    namespace, group = call.args
    if not (
        isinstance(namespace, ast.Call)
        and isinstance(namespace.func, ast.Name)
        and namespace.func.id == "globals"
        and not namespace.args
        and not namespace.keywords
    ):
        return None
    if not isinstance(group, ast.Constant) or not isinstance(group.value, str):
        return None
    return group.value


def discover(case_dir, excludes):
    records = []
    errors = []
    for path in sorted(case_dir.glob("test_*.py")):
        if any(fnmatch.fnmatch(path.name, pattern) for pattern in excludes):
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, SyntaxError) as error:
            errors.append(f"{path}: {error}")
            continue
        tests = [
            node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and any(is_cocotb_test(item) for item in node.decorator_list)
        ]
        groups = [group for node in tree.body if (group := registered_group(node))]
        if len(tests) == 1 and not groups:
            test = tests[0]
            if not isinstance(test, ast.AsyncFunctionDef):
                errors.append(f"{path}: cocotb test {test.name} must be async def")
                continue
            docstring = ast.get_docstring(test) or ""
            description = docstring.splitlines()[0] if docstring.splitlines() else ""
            record = {
                "case": path.stem,
                "module": f"cases.{path.stem}",
                "kind": "static",
                "test": test.name,
                "group": "",
                "description": description,
            }
        elif not tests and len(groups) == 1:
            expected_name = f"test_fault_{groups[0]}"
            if path.stem != expected_name:
                errors.append(
                    f"{path}: dynamic group {groups[0]!r} requires filename "
                    f"{expected_name}.py"
                )
                continue
            docstring = ast.get_docstring(tree) or ""
            description = docstring.splitlines()[0] if docstring.splitlines() else ""
            record = {
                "case": path.stem,
                "module": f"cases.{path.stem}",
                "kind": "dynamic",
                "test": "",
                "group": groups[0],
                "description": description,
            }
        else:
            errors.append(
                f"{path}: expected exactly one async top-level @cocotb.test() or "
                f"one register_group(globals(), literal), found {len(tests)} tests "
                f"and {len(groups)} groups"
            )
            continue
        records.append(record)
    if not records:
        errors.append(f"{case_dir}: no runnable test_*.py case modules discovered")
    if errors:
        raise ValueError("\n".join(errors))
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-dir", type=Path, required=True)
    parser.add_argument("--exclude", action="append", default=[])
    parser.add_argument(
        "--format", choices=("validate", "names", "modules", "count", "list", "details"),
        default="list",
    )
    args = parser.parse_args()
    try:
        records = discover(args.case_dir.resolve(), args.exclude)
    except ValueError as error:
        print(f"case discovery failed:\n{error}", file=sys.stderr)
        return 2

    if args.format == "names":
        print(" ".join(row["case"] for row in records))
    elif args.format == "modules":
        print(",".join(row["module"] for row in records))
    elif args.format == "count":
        print(len(records))
    elif args.format == "list":
        for row in records:
            print(row["case"])
    elif args.format == "details":
        width = max(len(row["case"]) for row in records)
        for row in records:
            suffix = f" - {row['description']}" if row["description"] else ""
            identity = (
                row["test"] if row["kind"] == "static"
                else f"dynamic group={row['group']}"
            )
            print(f"  {row['case']:<{width}}  [{identity}]{suffix}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
