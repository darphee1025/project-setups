#!/usr/bin/env python
import argparse
import subprocess
import logging
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

# import the scan-wrap generator so run.py can call it after reg generation
sys.path.insert(0, str(Path(__file__).parent.resolve()))
import gen_scan_wrap
from gen_ilb_interface import generate as generate_ilb_interface

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 基于脚本位置定位项目目录
SCRIPT_DIR = Path(__file__).parent.resolve()
DOC_DIR = SCRIPT_DIR.parent

# 默认配置（config.yaml 缺失或缺项时使用）
DEFAULTS = {
    'inputs_dir': 'inputs',
    'outputs_dir': 'outputs',
    'scripts_dir': 'scripts',
    'interface': {
        'prefix': 'JWQ796x_interface_',
        'sheet': 'interface',
    },
    'registers': {
        'prefix': 'JWQ796x_registers_',
        'name_template': 'reg_{name}',
    },
}

executed_commands = []


def load_config():
    """读取 config.yaml，缺失的键回退到 DEFAULTS。"""
    config_path = DOC_DIR / 'config.yaml'
    cfg = {}
    if config_path.exists() and yaml is not None:
        with open(config_path, 'r') as file:
            loaded = yaml.safe_load(file)
        if isinstance(loaded, dict):
            cfg = loaded
        else:
            logger.warning("config.yaml 不是映射格式，忽略并使用默认配置。")
    elif config_path.exists():
        logger.warning("PyYAML 未安装，使用与 config.yaml 当前内容一致的默认配置。")

    def pick(key):
        value = cfg.get(key, DEFAULTS[key])
        if isinstance(DEFAULTS[key], dict):
            merged = dict(DEFAULTS[key])
            if isinstance(value, dict):
                merged.update(value)
            return merged
        return value

    return {key: pick(key) for key in DEFAULTS}


def run_command(command, success_message):
    """运行命令并记录结果。"""
    try:
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        logger.info(success_message)
        if result.stdout:
            logger.debug("stdout:\n%s", result.stdout)
        if result.stderr:
            # 某些工具会通过 stderr 输出警告/info，这里统一以 warning 记录
            logger.warning("stderr:\n%s", result.stderr)
        executed_commands.append(command)
        return True
    except subprocess.CalledProcessError as e:
        logger.error("Command failed: %s", " ".join(command))
        logger.error("Return code: %d", e.returncode)
        if e.stdout:
            logger.error("stdout:\n%s", e.stdout)
        if e.stderr:
            logger.error("stderr:\n%s", e.stderr)
        return False


def discover(inputs_dir: Path, prefix: str):
    """扫描 inputs_dir 下匹配 <prefix>*.xlsx 的文件，返回 (xxxx, path) 列表。

    xxxx 为去掉前缀后的文件名主干（不含扩展名）。忽略 Excel 临时文件（~$ 开头）。
    """
    found = []
    for path in sorted(inputs_dir.glob(f"{prefix}*.xlsx")):
        if path.name.startswith('~$'):
            continue
        name = path.stem[len(prefix):]
        if not name:
            logger.warning("跳过无法提取名称的文件: %s", path.name)
            continue
        found.append((name, path))
    return found


def gen_interface(cfg, inputs_dir, outputs_dir, scripts_dir):
    """为每个 JWQ79825_interface_<xxxx>.xlsx 生成顶层 SV。"""
    prefix = cfg['interface']['prefix']
    sheet = cfg['interface']['sheet']
    gen_top = scripts_dir / 'gen_top.py'

    files = discover(inputs_dir, prefix)
    if not files:
        logger.info("未发现接口文件 (%s*.xlsx)，跳过顶层生成。", prefix)
    for xxxx, excel_path in files:
        output_path = outputs_dir / f"{xxxx}.sv"
        command = [
            sys.executable, str(gen_top),
            "-i", str(excel_path),
            "-s", sheet,
            "-o", str(output_path),
            "-m", xxxx,
        ]
        ok = run_command(command, f"{output_path.name} (top module '{xxxx}') generated successfully")
        if not ok:
            logger.error("Stopping due to failure while generating top for %s", excel_path.name)
            sys.exit(1)
        logger.info("-" * 80)


def gen_registers(cfg, inputs_dir, outputs_dir, scripts_dir):
    """为每个 JWQ79825_registers_<xxxx>.xlsx 生成寄存器 RTL/tex/task。"""
    prefix = cfg['registers']['prefix']
    name_template = cfg['registers']['name_template']

    files = discover(inputs_dir, prefix)
    if not files:
        logger.info("未发现寄存器文件 (%s*.xlsx)，跳过寄存器生成。", prefix)
    for xxxx, excel_path in files:
        name = name_template.format(name=xxxx).lower()

        scripts = [
            ("pulp_gen_table.py", f"{name}.tex", "LaTeX table"),
            ("gen_ilb_rtl.py", f"{name}.sv", "RTL"),
            ("gen_ilb_task.py", f"{name}_task.sv", "task SV"),
            ("gen_ilb_task_define.py", f"{name}_task_define.svh", "task define SVH"),
        ]

        for script, output, desc in scripts:
            script_path = scripts_dir / script
            output_path = outputs_dir / output
            command = [sys.executable, str(script_path), str(excel_path), "-o", str(output_path), "-n", name]
            ok = run_command(command, f"{output} ({desc}) generated successfully")
            if not ok:
                logger.error("Stopping due to failure in %s", script)
                sys.exit(1)
        logger.info("-" * 80)


def parse_args():
    parser = argparse.ArgumentParser(description="Generate register RTL, verification tasks and project documentation.")
    parser.add_argument(
        "--registers-only",
        action="store_true",
        help="generate the three JWQ79803 ILB banks in hdl/reg_bus and tasks in model/ilb_reg_bank",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    project = SCRIPT_DIR.parents[2]
    rtl_dir = project / "hdl" / "reg_bus"
    rtl_dir.mkdir(parents=True, exist_ok=True)
    generate_ilb_interface(rtl_dir, address_width=8, data_width=8)
    for filename in ("reg_bus_pkg.sv", "reg_bus_if.sv"):
        logger.info("Generated %-34s (%s)", filename, rtl_dir.relative_to(project))

    if args.registers_only:
        inputs = project / "doc" / "outputs"
        rtl_dir = project / "hdl" / "reg_bus"
        task_dir = project / "model" / "ilb_reg_bank"
        rtl_dir.mkdir(parents=True, exist_ok=True)
        task_dir.mkdir(parents=True, exist_ok=True)
        banks = ("79803", "otp", "user")
        outputs = (("rtl", ".sv"), ("task", "_task.sv"),
                   ("task_define", "_task_define.svh"))
        name_width = max(len(f"ilb_reg_bank_{bank}{suffix}")
                         for bank in banks for _, suffix in outputs)
        for bank in banks:
            workbook = inputs / f"JWQ79803_registers_{bank}.xlsx"
            name = f"ilb_reg_bank_{bank}"
            for kind, suffix in outputs:
                output_dir = rtl_dir if kind == "rtl" else task_dir
                output_path = output_dir / (name + suffix)
                command = [sys.executable, str(SCRIPT_DIR / f"gen_ilb_{kind}.py"),
                           str(workbook), "-n", name, "-o", str(output_path)]
                message = f"Generated {output_path.name}"
                if output_path.resolve().is_relative_to(project.resolve()):
                    relative_path = output_path.resolve().parent.relative_to(project.resolve())
                    message = f"Generated {output_path.name:<{name_width}} ({relative_path})"
                if not run_command(command, message):
                    sys.exit(1)
        return

    cfg = load_config()

    inputs_dir = DOC_DIR / cfg['inputs_dir']
    outputs_dir = DOC_DIR / cfg['outputs_dir']
    scripts_dir = DOC_DIR / cfg['scripts_dir']

    if not inputs_dir.exists():
        logger.error("Inputs directory not found: %s", inputs_dir)
        sys.exit(1)
    outputs_dir.mkdir(parents=True, exist_ok=True)

    gen_interface(cfg, inputs_dir, outputs_dir, scripts_dir)
    gen_registers(cfg, inputs_dir, outputs_dir, scripts_dir)

    # After interface stubs are generated, wrap dig_top/core_top with scan_ctrl.
    try:
        gen_scan_wrap.main()
        executed_commands.append([sys.executable, str(scripts_dir / "gen_scan_wrap.py"), "--legacy"])
        logger.info("scan_ctrl wrapper generated successfully")
    except SystemExit as e:
        # gen_scan_wrap returns 0 on success; propagate failures.
        if e.code:
            logger.error("gen_scan_wrap.py failed with exit code %s", e.code)
            sys.exit(e.code)

    logger.info("All commands executed successfully.")
    for cmd in executed_commands:
        logger.info("Command: %s", " ".join(cmd))

    with open(outputs_dir / 'executed_commands.txt', 'w') as f:
        for cmd in executed_commands:
            f.write(f"{' '.join(cmd)}\n")


if __name__ == "__main__":
    main()
