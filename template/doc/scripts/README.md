# 文档与设计辅助脚本

本目录包含从既有工程复制的脚本，保留原始逻辑、默认值和依赖，供检查、迁移和按项目适配；不能仅凭文件存在就视为适用于新工程。运行前检查输入、输出路径和脚本副作用，先在隔离目录验证，再决定是否使用。

- `gen_rtl_ilb_reg/`：Excel 寄存器解析、ILB RTL / task / 配置及报告辅助脚本。部分脚本包含原工程的名称、地址、模块、报告路径或寄存器行为，必须结合目标项目的总线协议、表格、生成器和规范逐项核对。
- `gen_cr_tree_diag/`：从时钟或复位表生成树图；依赖 Python、pandas 等，输入和图形应按目标工程核验。
- `gen_interface_workbook.mjs`、`preserve_interface_template_layout.py`：接口表生成及版式辅助脚本；前者绑定原工程的输入、输出、端口及命名，并依赖 Node.js、`@oai/artifact-tool`、Python 和 openpyxl，使用前需要适配。
- `make_bitfield_svg.py`、`test_make_bitfield_svg.py`：模板原有的寄存器位域 SVG 工具及测试；`make -C doc help` 查看入口。
- `gen_bfm_i2c_master/`、`gen_bfm_spi_master/`、`gen_rtl_cru/`、`gen_rtl_dig_top/`、`gen_rtl_ilb_matrix/`：源工程对应目录当前为空，保留为占位。

新工程需要自行提供项目规格、接口表、寄存器表、IP 模型及所需依赖；复制来的脚本不代表已完成 RTL 生成、功能验证或综合签核。

## 已发现的限制

- `gen_rtl_ilb_reg/gen_ilb_rtl.py` 直接读取随模板提供的 `registers_demo.xlsx` 时，地址中存在零宽字符（例如 `\u200b0x00`），当前解析器会报 `invalid literal for int()`；demo 是格式样例，不是已经确认的项目寄存器表。正式生成前应按项目规格填写并回读校验输出表，检查并处理地址格式；不要直接把 demo 当作有效寄存器定义。
- 在本机 `jw` 环境中，使用既有项目输出寄存器表和显式输出路径可生成一个 RTL 文件；这只说明该调用完成，不代表新项目 RTL、功能或综合已通过验证。
