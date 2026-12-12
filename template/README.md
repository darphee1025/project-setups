# __PROJECT_NAME__ 数字 IC 工程

本说明参考 `project-setups` 的通用工程结构，介绍各目录的用途。工程指引见 [AGENTS.md](AGENTS.md)，仿真目录和工作流程分别见 [sim/README.md](sim/README.md) 和 [sim/AGENTS.md](sim/AGENTS.md)。

- **目录已经存在**：按其实际职责组织资料；已有项目的结构和入口可能不同，调整前先了解现有实现。
- **目录尚不存在**：表示当前工程还未建立该部分，不代表对应功能或验证已经完成。开展相关工作时按需创建和填充，不必为了凑齐结构建立空目录。
- **生成结果**：日志、报告和波形等可能由工具按运行配置生成；具体位置和结果以对应流程的实际输出为准。

## 通用目录结构

```text
<project>/
├── AGENTS.md              # 工程约束、skill 选择与工作指引
├── README.md              # 项目目录和入口说明
├── Makefile               # 模板工程的顶层入口
├── project.mk             # 模板工程的项目配置
├── setup.sh               # 模板工程的环境入口
├── hdl/                   # 可综合数字 RTL；设计指引见 hdl/AGENTS.md
├── filelist/              # 编译源文件清单
├── doc/
│   ├── inputs/            # demo / signoff、竞品、板卡和其他 IP 资料
│   ├── outputs/           # 接口表、寄存器表、统一设计报告
│   ├── reference/         # 兼容旧模板的预留目录
│   └── scripts/           # 文档和表格生成辅助脚本
├── env/                   # 环境配置和依赖说明
├── model/                 # 宏行为模型、协议模型及验证参考模型
├── sim/                   # 仿真、验证环境和结果
│   ├── AGENTS.md
│   ├── README.md
│   ├── cocotb/
│   └── results/           # 仿真时按需生成
├── fpga/                  # FPGA wrapper 和板级适配，按项目配置
└── syn/                   # 综合、形式等价、DFT 和 FPGA 实现配置
```

`model/` 初始为空，需要的行为模型或参考模型按项目添加。模板不提供设计 RTL；示例测试用例不等于已完成产品设计或验证。`syn/` 和 `fpga/` 中的预留结构也不代表流程已配置或通过签核。

文档目录的详细结构、输入资料和输出路径见 [doc/README.md](doc/README.md)；默认设计报告位于 `doc/outputs/design_report/<project>_design_report.md`。

## 新工程起步

本工程由 `project-setups` 模板生成，不包含设计顶层 RTL。默认入口指向 `hdl/top/dig_top.sv`；先按项目创建顶层、核对 filelist 和仿真源文件，并将示例 testbench 和 smoke 用例适配到实际接口。模型、工艺库、约束、FPGA 板卡及综合工具需要按项目配置。

## 环境与运行

优先遵循项目和用户指定的运行环境；未另行规定时使用 `jw`。执行前先查看对应 suite 的 `make help`、文件清单和工具依赖。示例：

```sh
conda activate jw
source setup.sh
make help
make -C sim help
make -C sim/cocotb/chip help
```

不同 suite 的运行命令和输出位置可能不同；仿真结果只覆盖实际执行的设计、模型及场景。
