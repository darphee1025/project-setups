#!/usr/bin/env python3
"""Archive one cocotb waveform run with enough metadata to identify it."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--scope", choices=("chip", "fpga", "module", "pyuvm"), required=True)
    parser.add_argument("--case", required=True)
    parser.add_argument("--simulator", choices=("verilator", "vcs"), required=True)
    parser.add_argument("--source-wave", type=Path, required=True)
    parser.add_argument("--source-results", type=Path, required=True)
    parser.add_argument("--run-log", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--link-dir", type=Path, required=True)
    parser.add_argument("--command", required=True)
    parser.add_argument("--exit-code", type=int, required=True)
    parser.add_argument("--remove-source", action="store_true")
    return parser.parse_args()


def git_value(project_root: Path, *args: str) -> str | None:
    result = subprocess.run(
        ("git", *args),
        cwd=project_root,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def parse_results(results_file: Path) -> tuple[str, list[dict[str, object]]]:
    root = ET.parse(results_file).getroot()
    tests: list[dict[str, object]] = []
    statuses: list[str] = []
    for testcase in root.iter("testcase"):
        status = "PASS"
        if testcase.find("failure") is not None:
            status = "FAIL"
        elif testcase.find("error") is not None:
            status = "ERROR"
        elif testcase.find("skipped") is not None:
            status = "SKIP"
        statuses.append(status)

        properties = {
            item.get("name", ""): item.get("value", "")
            for item in testcase.findall("./properties/property")
        }
        tests.append(
            {
                "classname": testcase.get("classname"),
                "name": testcase.get("name"),
                "status": status,
                "random_seed": properties.get("random_seed"),
                "simulation_time_ns": properties.get("sim_time_stop"),
            }
        )
    if not statuses:
        overall = "NO_TESTS"
    elif "ERROR" in statuses:
        overall = "ERROR"
    elif "FAIL" in statuses:
        overall = "FAIL"
    elif "PASS" in statuses:
        overall = "PASS"
    else:
        overall = "SKIP"
    return overall, tests


def replace_relative_symlink(link_path: Path, target_dir: Path) -> None:
    link_path.parent.mkdir(parents=True, exist_ok=True)
    if os.path.lexists(link_path) and not link_path.is_symlink():
        raise FileExistsError(f"refusing to replace non-symlink path: {link_path}")

    relative_target = os.path.relpath(target_dir.resolve(), link_path.parent.resolve())
    temporary_link = link_path.with_name(f".{link_path.name}.tmp.{os.getpid()}")
    if os.path.lexists(temporary_link):
        temporary_link.unlink()
    temporary_link.symlink_to(relative_target, target_is_directory=True)
    os.replace(temporary_link, link_path)


def main() -> int:
    args = parse_args()
    if not args.run_log.is_file():
        raise FileNotFoundError(f"required run log is missing: {args.run_log}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    wave_name = "wave.fsdb" if args.simulator == "vcs" else "wave.vcd"
    archived_wave = args.output_dir / wave_name
    archived_results = args.output_dir / "results.xml"
    archived_log = args.output_dir / "simulation.log"
    archived_manifest = args.output_dir / "run.json"

    for stale_artifact in (
        args.output_dir / "wave.vcd",
        args.output_dir / "wave.fsdb",
        archived_results,
        archived_log,
        archived_manifest,
    ):
        if stale_artifact.exists():
            stale_artifact.unlink()

    waveform_available = args.source_wave.is_file()
    results_available = args.source_results.is_file()
    if waveform_available:
        shutil.copy2(args.source_wave, archived_wave)
    if results_available:
        shutil.copy2(args.source_results, archived_results)
    shutil.copy2(args.run_log, archived_log)

    result = "ERROR" if args.exit_code else "NO_RESULTS"
    tests: list[dict[str, object]] = []
    results_parse_error = None
    if results_available:
        try:
            result, tests = parse_results(archived_results)
        except ET.ParseError as error:
            results_parse_error = str(error)
            result = "ERROR"
    if args.exit_code and result not in ("FAIL", "ERROR"):
        result = "ERROR"

    status_text = git_value(args.project_root, "status", "--porcelain")
    metadata = {
        "schema_version": 2,
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "scope": args.scope,
        "random_seed": os.environ.get("COCOTB_RANDOM_SEED"),
        "case": args.case,
        "simulator": args.simulator,
        "command": args.command,
        "command_exit_code": args.exit_code,
        "waveform": wave_name if waveform_available else None,
        "results": "results.xml" if results_available else None,
        "log": archived_log.name,
        "artifacts_complete": waveform_available and results_available,
        "git_commit": git_value(args.project_root, "rev-parse", "HEAD"),
        "git_dirty": bool(status_text) if status_text is not None else None,
        "result": result,
        "tests": tests,
    }
    if results_parse_error:
        metadata["results_parse_error"] = results_parse_error
    archived_manifest.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    replace_relative_symlink(args.link_dir / "latest", args.output_dir)
    replace_relative_symlink(args.link_dir / f"latest-{args.simulator}", args.output_dir)

    if args.remove_source:
        for source_artifact in (args.source_wave, args.source_results, args.run_log):
            if source_artifact.is_file() and source_artifact.resolve() not in {
                archived_wave.resolve(),
                archived_results.resolve(),
                archived_log.resolve(),
            }:
                source_artifact.unlink()

    print(f"WAVE: {archived_wave.resolve() if waveform_available else 'not generated'}")
    print(f"META: {archived_manifest.resolve()}")
    print(f"LATEST: {(args.link_dir / 'latest').resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
