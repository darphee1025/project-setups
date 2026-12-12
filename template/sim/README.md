# 仿真与验证

本说明以 `project-setups` 的通用 RTL 工程结构为参考，指导 `sim/` 的组织方式。目录树列出的是已有或计划建立的目录，实际状态以工程文件为准。验证流程与 skill 指引见 [AGENTS.md](AGENTS.md)。

- **目录已经存在**：按照下面说明的职责组织内容，沿用当前工程已有的文件和测试入口；如果实际结构不同，应先了解其用途，再结合任务逐步调整。
- **目录尚不存在**：表示当前工程还未建立该部分，不代表相应功能或验证已经完成。需要开展对应工作时，再按下面的结构创建并补充实际内容；不要求为了凑齐目录而创建空目录。
- **结果目录**：`results/` 及其子目录由相关仿真运行按需生成，未出现时表示尚未在该位置生成结果，不能据此判断测试是否通过。

## 目录结构

```text
sim/
├── AGENTS.md                  # 仿真流程与 skill 指引
├── README.md                  # 本说明
├── Makefile                   # 仿真入口与帮助
├── bin/                       # 仿真运行工具，例如 gogo、vlgo
├── pattern/
│   └── smoke_case/            # SystemVerilog 示例用例
├── src/
│   ├── stimv/                 # SystemVerilog testbench 和辅助模块
│   ├── fpga/                  # FPGA 仿真相关文件预留
│   └── src_tcl/               # 仿真 Tcl 文件预留
├── cocotb/
│   ├── common/                # 共用组件、Make 支持和波形归档
│   ├── module/
│   │   └── dig_top/           # 模块级示例；按项目扩展其他模块
│   │       ├── Makefile
│   │       ├── cases/         # 测试场景
│   │       ├── tb/            # 驱动、监测和辅助组件
│   │       └── spec/          # 设计想法、验证关注点及依据
│   ├── chip/
│   │   ├── Makefile
│   │   ├── cases/
│   │   ├── tb/
│   │   └── spec/
│   └── fpga/
│       ├── Makefile
│       ├── cases/
│       ├── tb/
│       └── spec/
├── pyuvm/
│   ├── Makefile
│   ├── env.py                 # pyuvm 环境示例
│   ├── cases/
│   └── tb/
├── formal/                    # 形式验证目录预留
└── results/                   # 仿真运行后按需生成
```

模板不提供设计顶层 RTL。默认示例引用 `hdl/top/dig_top.sv`；运行前先添加项目 RTL、核对源文件和顶层，并将示例 testbench 与 smoke case 适配到实际接口。FPGA 目录用于相关仿真，不代表已完成 FPGA 实现或实板验证。

`spec/` 可记录设计想法、验证关注点、规格来源、预期结果和待确认项；其中的想法不一定已经确认为最终需求。新建或更新模块验证时，按适用范围逐步补充。

## 仿真结果

在 `project-setups` 模板中，`results/` 不在创建工程时预先生成；运行产生结果后，目录及其子目录按需创建。模板的 Cocotb 和 pyuvm 结果按验证范围组织，例如：

```text
sim/results/
├── module/dig_top/
├── chip/
├── fpga/
└── pyuvm/
```

波形归档通常位于对应范围的 `waves/<case>/<sim>/` 下；覆盖率文件及其他结果以具体命令的输出为准。传统 SystemVerilog 流程还可能使用 `sim/logs/` 和 `sim/waves/`。不同项目可能采用其他位置，运行前先查看对应 Makefile 的 `help`。

## 入口示例

在通过 `project-setups` 新建的工程根目录执行：

```sh
conda activate jw
source setup.sh
make -C sim help
make -C sim/cocotb/module/dig_top help
make -C sim/cocotb/chip help
make -C sim/cocotb/fpga help
make -C sim/pyuvm help
```

不同项目和 suite 支持的测试、波形及覆盖率目标可能不同；以实际 `make help` 和各自说明为准。运行结果只代表实际执行的场景与模型，不能直接证明模拟、物理实现或硅片行为。

## 模板使用限制

传统 `gogo` 示例支持 `<pattern> -vl` 和 `<pattern> -vcs`，不包含旧工程专用的 post-layout、FSDB、coverage database、NCSIM、`all` 或 SPI/model 选项；需要时须按项目移植。`ptn.sv` 由 `project_tb.sv` 包含，不能假定兼容所有旧 pattern。

VCS 需要单独安装及许可证；Cocotb FSDB 还需要 Verdi PLI，工具可用性及结果应在实际环境中验证。传统 VCS smoke 使用 VCD。模板 Makefile 的源文件路径不支持包含空格。
