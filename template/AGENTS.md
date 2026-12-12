# 项目工程指引

## 规格、竞品和设计决策

- 开始工作前检查项目已有规格、接口、寄存器资料和当前实现；区分已确认需求、设计假设和待确认问题。
- 项目指定竞品资料时，结合本次变更范围核对相关功能、时序和接口，记录来源、适用条件、一致点、差异及未确认项。竞品行为与本项目要求有区别时，不得自行将差异视为错误或已获批准的需求。
- 从系统角度划分数字与模拟职责，优先评估可由数字实现的功能，同时考虑模拟接口、时序、功耗、工艺和安全约束；具体分工依据项目规格确定。

## 开发环境与实现

- 按用户或项目指定的环境运行；项目未另行规定时，优先使用 `conda activate jw`，并说明环境或工具不可用的情况。
- 设计 RTL 必须可综合，遵循 `digital-designer-skill` 和项目编码规则；验证代码与设计 RTL 的要求分别处理。
- 常规功能 RTL 不将复位或时钟信号作为普通数据使用。时钟、复位生成与同步、项目明确允许的分频及 debug 时钟输出，按项目约束处理。
- 优先复用项目已有、功能和接口匹配的公共模块；时钟复位网络使用项目指定的结构、公共单元和约束，不假定其他工程已有同名模块或技术库。
- 数字核心、数模接口、寄存器总线及协议转换按项目既定架构和接口规格实现；不要擅自引入固定模块层级或总线协议。

## Skill 发现与来源

- 执行相关任务前，先从当前环境的可用 skill 列表查找并读取对应的本地 `SKILL.md`；已安装的本地 skill 优先，遵守当前版本和项目规则。
- 需要的 skill 不可用时，向用户说明缺失项；如已知来源则提供对应 GitHub 地址，供用户自行安装。不要擅自安装、覆盖或猜测来源；来源未知时明确标注，并继续不依赖该 skill 的可行工作。
- 以下地址是对应 skill 的上游来源，已安装时仍使用本地版本；本地版本可能含有上游没有的修改，安装或更新前应自行核对。

| Skill | 用途 | GitHub 来源 |
| --- | --- | --- |
| `markitdown` | 将 PDF 等资料转换成便于检索的 Markdown；本机 skill：`/Users/xiaodafei/.codex/skills/markitdown/SKILL.md`，其他环境先查找本地可用 skill | 待提供 |
| `architecture-diagrams` | 芯片和系统架构图、模块关系及交互式图表 | https://github.com/quangdangle/architecture-diagrams-skill/tree/main/architecture-diagrams |
| `drawio-skill` | 可编辑 draw.io 图、竞品图及截图重绘 | https://github.com/Agents365-ai/drawio-skill/tree/main/skills/drawio-skill |
| `spreadsheets:Spreadsheets` | 接口及寄存器 Excel 表格处理 | 由当前环境提供；来源待提供 |
| `digital-reg-generator` | 根据寄存器 Excel 和总线规格生成或更新 RTL | 待提供 |
| `interface-md-typora` / `register-md-typora` | 接口及寄存器 Markdown 文档 | 待提供 |
| `digital-designer-skill` | 可综合 RTL 设计与编码规则 | 待提供 |
| `digital-verify-skill` | Cocotb、pyuvm 和验证流程 | 待提供 |
| `digital-coverage-report-verilator` | Verilator 代码覆盖率报告 | 待提供 |
| `design-report-md-typora` | IC 设计报告的生成和更新 | 待提供 |

## 文档目录与交付路径

- `doc/inputs/demo/` 保存表格、时钟复位及 `signoff/` 示例；`doc/inputs/reference/specification/` 保存竞品规格原件，`doc/inputs/reference/fpga_board/` 保存板卡和引脚资料，`doc/inputs/reference/ip/` 按项目保存其他 IP 资料。
- `doc/outputs/` 保存按项目生成的接口表、寄存器表及其他交付；`<project>` 代表项目名，寄存器表的 `<category>` 是实际寄存器类别或组，例如 `spec`、`user`、`otp`、`efuse`。 各产物的输入依据、生成方式及默认路径集中见 `doc/AGENTS.md`；已有项目或用户指定位置优先。
- 设计规格和设计报告统一记录在 `doc/outputs/design_report/<project>_design_report.md`；图表按需保存在同目录 `svgs/`。不另建 `design_spec/`；已有项目或用户指定的其他报告路径优先，勿擅自迁移、覆盖或重复创建。
- `doc/scripts/` 存放复制的生成与检查脚本，使用前阅读 `doc/scripts/README.md`，核对项目专用默认值、输入输出、依赖及副作用；空目录仅为预留，不能假定生成器已实现。

## 输入资料处理

1. 使用工程自身 `doc/inputs/demo/` 中的接口、寄存器、配置及签核示例；保留原始文件与扩展名，已有 demo 不擅自覆盖。必要时使用 `signoff/` 下的约束说明和验证清单示例。
2. 检查 `doc/inputs/demo/` 中可用的模板；读取 `doc/inputs/reference/` 中与任务有关的竞品规格、板卡和其他 IP 资料，并核对已有 RTL、接口、寄存器和项目指引。
3. 需要将竞品、板卡或 IP 的 PDF 转为可检索文本时，先使用本地 `markitdown` skill；按 skill 检查工具、依赖和转换结果。生成的 Markdown 与对应 PDF 放在同一目录，默认同名并使用 `.md` 扩展名（例如 `spec.pdf` → `spec.md`）；若同名文件已存在，先核对，避免覆盖或混淆。保留 PDF 原件，关键表格、图示、条件和时序回看原文，记录文档版本、章节或页码；转换内容不代表逐页完整还原，竞品行为不自动等同于本项目需求。
4. FPGA 板卡资料用于核对器件资源、引脚、约束和接口适配；IP 资料用于核对接口、模型、时序和使用条件。资料未提供或结论不确定时，记录缺项和待确认问题。
5. `demo/` 只提供工作簿格式、列、样式和相关工具接口；示例中的项目名称、地址、复位值、功能和数据不能自动当作新项目需求。`otp_config_demo.xlsm` 含 VBA；复制和按需生成时保留宏，未经明确要求不运行宏。

## outputs 的来源和生成方式

| 输出 | 从哪些输入得到 | 如何处理和检查 |
| --- | --- | --- |
| `<project>_analog_digital_interface.xlsx` | 格式来自 `doc/inputs/demo/interface_demo.xlsx`；内容来自项目数模接口需求、设计方案和相关 RTL/接口资料 | 使用 `spreadsheets:Spreadsheets` 等适用工具，以 demo 的 `Info`、`Usage`、`History`、`interface` 工作表及其布局为依据；从数字顶层视角逐项核对名称、方向、位宽、默认值、模式和描述。 |
| `<project>_registers_<category>.xlsx` | 格式来自 `doc/inputs/demo/registers_demo.xlsx`；内容来自竞品资料、项目需求及已确认的寄存器设计 | 以 demo 的 `Info`、`History`、`IPREGLIST_rel1.0.0`、`IPREGMAP_rel1.0.0` 工作表及其布局为依据；核对地址与基址/偏移、位域、复位、访问属性、保留位、描述和字段覆盖，不同类别按项目实际拆分。 |
| 项目 OTP/eFuse 配置表（如需要） | 格式参考 `doc/inputs/demo/otp_config_demo.xlsm`；内容来自本项目已确认的 OTP/eFuse 配置和 IP 资料 | 仅在项目需要时生成，保留所需格式与宏文件类型；使用适当工具检查输出和兼容性，不执行未经要求的 VBA。 |
| 项目 DFT/测试表（如需要） | 格式参考 `doc/inputs/demo/dft_test_demo.xlsx`；内容来自本项目 DFT、测试模式和接口定义 | 仅在项目需要时生成并核对端口、模式、复用及测试语义。 |
| `design_report/<project>_design_report.md` | 项目设计输入、接口表、寄存器表、设计决策、当前 RTL，以及实际仿真和检查结果 | 使用 `design-report-md-typora`，按适用情况配合 `interface-md-typora`、`register-md-typora`；写清模块职责、接口、寄存器、实现状态、竞品比较、验证证据和待确认项。 |
| `design_report/svgs/` 中的图表 | 报告涉及的当前 RTL、已确认设计、表格或时序资料 | 使用适用的架构图、寄存器图或时序图 skill 生成；以相对路径供报告引用，并核对图表、文字和来源。 |

- 接口表和寄存器表保留 demo 的适用工作表、表头与列顺序、公式、样式，以及项目要求的说明和变更记录；生成后回读检查。工作表名称以上述实际 demo 为准，使用其他版本时先检查对应名称，不擅自改名。字段冲突、缺项和歧义写明来源及待确认状态，不自行编造。
- 在输出表的现有 `Info`、`History` 或其他适当说明位置记录所用 demo 的文件名及位置、项目输入资料和生成/更新说明；不存在对应页面时遵循该 demo 的结构，不强行新增工作表。项目字段内容应能追溯到规格、接口资料或已确认设计决策。
- 若缺少必要 demo、规格或板卡/IP 资料，先检查项目已有文件和可用工具；仍缺失时说明具体缺项，继续不依赖缺失资料的工作，不能把占位内容当作完成。
- `design_report/` 是设计规格和设计报告的统一位置；不单独建立 `design_spec/`。报告按需创建或更新，不覆盖已有历史内容。

## 从表格到 RTL 与验证

- 根据已确认的寄存器表、项目总线和协议帧规格，使用 `digital-reg-generator`，结合 `digital-designer-skill` 和项目已有生成器，生成或更新可综合寄存器 RTL、必要的总线转换及 filelist。项目采用 ILB 且没有既定 RTL 输出位置时，按需创建 `hdl/ilb_bus/`，放置寄存器 bank、ILB 接口/协议定义、地址译码及 bus matrix；使用现有布局或用户指定位置时遵循既定路径。`doc/outputs/` 中的表格是文档和生成输入，不是 RTL 输出位置。
- 核对生成 RTL 与表格中的地址、位段、复位值、访问属性、保留位及接口连接；多 bank 选择、地址覆盖和总线时序等不能从表格推断时，保留待确认项。
- 根据数模接口表及项目架构核对顶层端口和数模连接；是否生成顶层 RTL、使用哪个生成器和输出位置，以项目实际工具和任务范围为准。
- 用 `digital-verify-skill` 建立或更新 Cocotb/pyuvm 等验证场景，必要时使用 `digital-coverage-report-verilator` 分析代码覆盖率。测试预期应来自规格、竞品资料和已确认设计意图，避免仅以当前 RTL 反推预期。

## 仿真、验证与文档

- 处理 `hdl/` 下的数字 RTL 设计、编码或评审时，先阅读 `hdl/AGENTS.md`；其中的功能目录仅在项目需要时建立。
- 处理接口表、寄存器表、文档生成或相关 RTL 生成任务时，先阅读 `doc/AGENTS.md`。
- 处理仿真、验证或相关设计报告任务时，先阅读 `sim/AGENTS.md`，按适用范围开展测试与迭代。
- 结果必须与实际运行范围、工具和配置一致；区分静态检查、仿真、覆盖率以及物理实现或硬件验证。
- 根据交付格式和任务需要，使用 `architecture-diagrams` 或 `drawio-skill` 绘制系统、数字模块及流程架构图；图中连接和层级应与已确认规格或当前 RTL 一致，并说明依据。
- 按用户要求绘制或重绘竞品图、截图时，使用 `drawio-skill`；优先利用 PDF 矢量信息，保留器件、引脚、文字、连接和相对布局，关键连线吸附端子，不用整张图片替代可编辑对象。导出后与原图逐项对照并说明差异。

## 项目特定约束

- 在这里补充实际项目的竞品资料路径、架构、接口协议、时钟复位、数模边界、安全约束和例外；未确定的内容标为待确认，不从其他项目直接复制。
