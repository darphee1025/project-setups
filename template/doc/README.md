# 项目文档目录

本目录提供项目资料和交付物的组织方式。已存在的目录按职责使用；缺少的目录在开展对应工作时再建立。目录存在不代表设计或验证已经完成。

```text
doc/
├── inputs/
│   ├── demo/                           # 示例表格及签核模板
│   │   ├── interface_demo.xlsx
│   │   ├── registers_demo.xlsx
│   │   ├── otp_config_demo.xlsm
│   │   ├── dft_test_demo.xlsx
│   │   ├── cru_clock_table.csv
│   │   ├── cru_reset_table.csv
│   │   └── signoff/                    # 约束和模块验证清单示例
│   └── reference/
│       ├── specification/              # 竞品 datasheet 与规格原件
│       │   ├── <spec>.pdf / <spec>.md  # PDF 原件及同目录转换文本
│       │   ├── markdown/                # 旧结构预留，不作为新转换默认位置
│       │   └── draw.io/                # 竞品图重绘资料
│       ├── fpga_board/                 # 板卡手册、原理图、引脚分布
│       │   ├── <board>.pdf / <board>.md # PDF 原件及同目录转换文本
│       │   └── markdown/                # 旧结构预留，不作为新转换默认位置
│       └── ip/                         # 按项目提供的其他 IP 资料
├── outputs/
│   ├── <project>_analog_digital_interface.xlsx
│   ├── <project>_registers_<category>.xlsx
│   └── design_report/
│       ├── <project>_design_report.md  # 设计规格及报告，按需生成
│       └── svgs/                       # 报告图表目录，内容按需生成
├── scripts/                            # 文档和 RTL 生成/检查脚本
├── Makefile                            # 文档工具入口
└── reference/                          # 旧模板兼容预留
```

`<project>` 是项目名；`<category>` 表示项目实际寄存器类别或组，如 `spec`、`user`、`otp`、`efuse`。只生成项目需要的文件，示例不代表所有类别必须存在。

| 输出 | 格式依据 | 项目内容依据 |
| --- | --- | --- |
| 数模接口表 | `inputs/demo/interface_demo.xlsx` | 数模接口需求、设计方案和 RTL/接口资料 |
| 寄存器表 | `inputs/demo/registers_demo.xlsx` | 竞品资料、项目需求及已确认的寄存器设计 |
| 配置或测试表（按需） | `inputs/demo/otp_config_demo.xlsm` 或 `dft_test_demo.xlsx` | 项目实际配置、IP、DFT 和测试模式 |
| 设计报告 | 项目表格、规格、设计资料、当前 RTL 和实际验证证据 | 使用 `design-report-md-typora` 按适用章节生成或更新 |

`demo/` 文件保留示例内容，只作格式和工具接口参考；复制使用时不得把示例值当作当前项目数据。`signoff/` 文件也是示例。含 VBA 的 `.xlsm` 应保留所需格式，未经明确要求不运行宏。

`reference/` 中的竞品、板卡和 IP 目录只预留结构，需要的资料由项目提供；使用 `markitdown` 转换 PDF 时，生成的 Markdown 与对应 PDF 同目录保存，提取文本不替代原件。项目其他 IP 按需归入 `inputs/reference/ip/`，不预设具体 IP。旧的 `doc/reference/` 为兼容既有模板而保留，新资料优先归入 `inputs/reference/`。

设计规格和报告统一使用 `outputs/design_report/`，不另设 `design_spec/`；已有项目或用户指定的路径优先。`sim/cocotb/module/<module>/spec/` 是模块验证关注点和假设的工作区。

执行 `make -C doc help` 查看模板已有的文档工具；复制的脚本、依赖、项目专用默认值及空目录说明见 [scripts/README.md](scripts/README.md)。运行前先核对适用性，不得直接把原项目默认值当作新项目数据。

项目采用 ILB 且没有既定输出路径时，寄存器 bank 和总线互连 RTL 按需放在 `hdl/ilb_bus/`；详细规则见 [AGENTS.md](AGENTS.md)。该目录和 bus matrix 不会仅因模板存在而自动生成。
